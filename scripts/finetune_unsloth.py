#!/usr/bin/env python3
"""Fine-tuning Cyber AI avec Unsloth + QLoRA.

À exécuter sur un GPU loué (RunPod, Vast.ai, Lambda Labs).
GPU recommandé : RTX 3090/4090 (24 Go VRAM) ou A100 40 Go.

Setup sur le GPU :
    pip install unsloth
    pip install --no-deps trl peft accelerate bitsandbytes

Usage :
    python finetune_unsloth.py --dataset dataset_cyberai.jsonl --base-model unsloth/Qwen2.5-14B-bnb-4bit
"""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Fine-tune Cyber AI avec Unsloth")
    parser.add_argument("--dataset", required=True, help="Fichier JSONL au format ShareGPT")
    parser.add_argument("--base-model", default="unsloth/Qwen2.5-14B-bnb-4bit",
                        help="Modèle de base (HuggingFace)")
    parser.add_argument("--output-dir", default="./cyberai-finetuned", help="Répertoire de sortie")
    parser.add_argument("--epochs", type=int, default=3, help="Nombre d'époques")
    parser.add_argument("--batch-size", type=int, default=2, help="Batch size par GPU")
    parser.add_argument("--lr", type=float, default=2e-4, help="Learning rate")
    parser.add_argument("--max-seq-length", type=int, default=4096, help="Longueur max de séquence")
    parser.add_argument("--lora-r", type=int, default=16, help="LoRA rank")
    parser.add_argument("--lora-alpha", type=int, default=16, help="LoRA alpha")
    parser.add_argument("--export-gguf", action="store_true", help="Exporter en GGUF Q4_K_M")
    args = parser.parse_args()

    print("=" * 60)
    print("  CYBER AI — Fine-tuning avec Unsloth + QLoRA")
    print("=" * 60)

    # ── 1. Charger le modèle ──
    print(f"\n[1/5] Chargement du modèle : {args.base_model}")
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base_model,
        max_seq_length=args.max_seq_length,
        dtype=None,  # auto-détection
        load_in_4bit=True,
    )

    # ── 2. Configurer LoRA ──
    print(f"\n[2/5] Configuration QLoRA (r={args.lora_r}, alpha={args.lora_alpha})")
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_r,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        lora_alpha=args.lora_alpha,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    # ── 3. Préparer le dataset ──
    print(f"\n[3/5] Chargement du dataset : {args.dataset}")
    from datasets import load_dataset
    from unsloth.chat_templates import get_chat_template

    tokenizer = get_chat_template(tokenizer, chat_template="chatml")

    dataset = load_dataset("json", data_files=args.dataset, split="train")
    print(f"  → {len(dataset)} exemples chargés")

    def formatting_prompts_func(examples):
        convos = examples["conversations"]
        texts = []
        for convo in convos:
            messages = []
            for turn in convo:
                role_map = {"system": "system", "human": "user", "gpt": "assistant"}
                messages.append({
                    "role": role_map.get(turn["from"], turn["from"]),
                    "content": turn["value"],
                })
            text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
            texts.append(text)
        return {"text": texts}

    dataset = dataset.map(formatting_prompts_func, batched=True)

    # ── 4. Entraînement ──
    print(f"\n[4/5] Entraînement ({args.epochs} époques, lr={args.lr})")
    from trl import SFTTrainer
    from transformers import TrainingArguments

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        dataset_text_field="text",
        max_seq_length=args.max_seq_length,
        dataset_num_proc=2,
        packing=True,
        args=TrainingArguments(
            per_device_train_batch_size=args.batch_size,
            gradient_accumulation_steps=4,
            warmup_steps=5,
            num_train_epochs=args.epochs,
            learning_rate=args.lr,
            fp16=True,
            logging_steps=1,
            optim="adamw_8bit",
            weight_decay=0.01,
            lr_scheduler_type="linear",
            seed=42,
            output_dir=args.output_dir,
            save_strategy="epoch",
        ),
    )

    trainer_stats = trainer.train()
    print(f"\n  Temps d'entraînement : {trainer_stats.metrics['train_runtime']:.0f}s")
    print(f"  Loss finale : {trainer_stats.metrics['train_loss']:.4f}")

    # ── 5. Export ──
    print(f"\n[5/5] Sauvegarde → {args.output_dir}")
    model.save_pretrained(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)

    if args.export_gguf:
        print("\n  Export GGUF Q4_K_M...")
        model.save_pretrained_gguf(
            args.output_dir + "-gguf",
            tokenizer,
            quantization_method="q4_k_m",
        )
        gguf_path = Path(args.output_dir + "-gguf")
        gguf_files = list(gguf_path.glob("*.gguf"))
        if gguf_files:
            print(f"  → {gguf_files[0]} ({gguf_files[0].stat().st_size / 1e9:.1f} Go)")
            print(f"\n  Copie sur le VPS :")
            print(f"  scp {gguf_files[0]} user@VPS:/opt/cyber-ai/models/")
            print(f"  Puis redémarre llama-server avec le nouveau modèle.")

    print("\n" + "=" * 60)
    print("  Fine-tuning terminé !")
    print("=" * 60)


if __name__ == "__main__":
    main()
