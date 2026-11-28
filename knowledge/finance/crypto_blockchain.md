# Cryptomonnaies et blockchain

## Blockchain : principes

Une blockchain est un registre distribue, immutable et transparent. Chaque bloc contient un ensemble de transactions, le hash du bloc precedent et un nonce. La chaine est maintenue par un reseau de noeuds qui valident les transactions selon un mecanisme de consensus.

Proprietes fondamentales :
- **Decentralisation** : aucune autorite centrale ne controle le reseau.
- **Immutabilite** : une fois inscrite, une transaction ne peut etre modifiee sans refaire le travail de tous les blocs suivants.
- **Transparence** : toutes les transactions sont visibles publiquement (pseudonymes, pas anonymes).

## Mecanismes de consensus

### Proof of Work (PoW)
Les mineurs resolvent un probleme cryptographique (trouver un nonce tel que le hash du bloc respecte une difficulte cible). Le premier a trouver gagne la recompense de bloc. Consommation energetique elevee. Utilise par Bitcoin.

### Proof of Stake (PoS)
Les validateurs mettent en jeu (staking) des jetons. La probabilite d'etre choisi pour valider un bloc est proportionnelle au montant stake. Penalites (slashing) en cas de comportement malhonnete. Utilise par Ethereum depuis The Merge (septembre 2022).

### Autres mecanismes
- **DPoS (Delegated PoS)** : les detenteurs votent pour des delegues (EOS, Tron).
- **PoA (Proof of Authority)** : validateurs identifies et de confiance (reseaux prives).
- **BFT variants** : Tendermint, HotStuff — tolerants aux pannes byzantines.

## Bitcoin (BTC)

Cree en 2009 par Satoshi Nakamoto. Offre maximale fixee a 21 millions de BTC (halving tous les ~4 ans). Temps de bloc : ~10 minutes. Langage de script limite (non Turing-complet). Principaux usages : reserve de valeur, transferts internationaux. Lightning Network : couche 2 pour des transactions rapides et peu couteuses.

## Ethereum (ETH)

Lance en 2015 par Vitalik Buterin. Plateforme de smart contracts Turing-complete (EVM). Transition vers PoS achevee en 2022. Gas : unite mesurant le cout d'execution des operations sur l'EVM. EIP-1559 : mecanisme de frais avec base fee brulée et priority fee pour le validateur.

### Smart contracts

Un smart contract est un programme auto-executant deploye sur la blockchain. Une fois deploye, son code est immutable (sauf patron de proxy upgradeable). Les interactions sont des transactions qui coutent du gas. Langages : Solidity (principal), Vyper. Vulnerabilites courantes : reentrancy, integer overflow, oracle manipulation.

## Finance decentralisee (DeFi)

La DeFi reproduit les services financiers traditionnels sans intermediaire via des smart contracts.

Protocoles majeurs :
- **DEX (Decentralized Exchanges)** : Uniswap, Curve — echange de jetons via des pools de liquidite et des AMM (Automated Market Makers).
- **Lending/Borrowing** : Aave, Compound — prets et emprunts avec colateral crypto. Liquidation si le ratio de colateral descend sous le seuil.
- **Stablecoins** : USDT et USDC (adosses a des reserves fiat), DAI (sur-colateralise en crypto).
- **Yield farming** : fournir de la liquidite a un protocole en echange de rendements (rewards en jetons de gouvernance).

Risques : bugs de smart contracts, perte impermanente (impermanent loss) pour les fournisseurs de liquidite, risque de depegging des stablecoins, attaques flash loan.

## Securite et bonnes pratiques

- Utiliser un hardware wallet (Ledger, Trezor) pour le stockage long terme.
- Verifier les adresses de contrat avant interaction.
- Ne jamais partager sa phrase de recuperation (seed phrase).
- Diversifier entre plusieurs protocoles et chaines.
- Auditer les smart contracts avant d'y deposer des fonds (CertiK, Trail of Bits, OpenZeppelin).
