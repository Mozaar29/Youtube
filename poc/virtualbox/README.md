# PoC VirtualBox + Cloud-Init (Ubuntu/Debian)

Script de validation technique : crée une VM VirtualBox de bout en bout
(disque, réseau IP statique, installation OS via cloud-init, démarrage
headless, attente SSH, vérifications post-install) **sans aucune
intervention manuelle**. Fonctionne sur host Linux ou Windows.

## Principe

Plutôt que de booter un installeur (long, interactif par nature), le
script part d'une image cloud officielle Ubuntu/Debian (qcow2, déjà
"installée") et la configure au premier boot via **cloud-init**, exactement
comme le fait déjà le driver Proxmox de l'app principale
(`app/drivers/proxmox_driver.py`) — seule la mécanique de création de VM
change (VBoxManage au lieu de l'API Proxmox).

Étapes :

1. Téléchargement et cache de l'image cloud (`.img`/qcow2).
2. Conversion qcow2 → VDI avec `qemu-img`, puis redimensionnement du disque.
3. Génération d'une ISO "NoCloud" (volume `cidata`) contenant
   `user-data` (utilisateur, mot de passe, paquets, timezone, bannière),
   `meta-data` et `network-config` (IP statique) — générée en pur Python
   avec `pycdlib`, donc aucun outil externe type `genisoimage` requis.
4. Création de la VM via `VBoxManage` (disque SATA + lecteur DVD avec
   l'ISO seed + carte réseau host-only).
5. Démarrage headless (`VBoxManage startvm --type headless`).
6. Attente active de la disponibilité du port SSH sur l'IP statique.
7. Connexion SSH (`paramiko`) et vérifications : OS, fuseau horaire,
   bannière `/etc/motd`, statut `cloud-init`, paquets installés.

## Prérequis

- Python 3.10+
- **VirtualBox** avec `VBoxManage` dans le `PATH`
- **qemu-img** dans le `PATH` (paquet `qemu-utils` sous Linux ; sous
  Windows, installable via le paquet QEMU pour Windows, ou `choco install
  qemu`)
- Un réseau **host-only** VirtualBox existant (`VBoxManage list
  hostonlynets` ou `hostonlyifs` selon la version) — VirtualBox en crée un
  par défaut (`vboxnet0` / `VirtualBox Host-Only Ethernet Adapter`).

```bash
pip install -r poc/virtualbox/requirements.txt
```

## Utilisation

```bash
cp poc/virtualbox/config.example.yaml poc/virtualbox/config.yaml
# éditez config.yaml : IP statique dans le sous-réseau de votre réseau
# host-only, identifiants, etc.

python poc/virtualbox/vbox_poc.py --config poc/virtualbox/config.yaml
```

Ajoutez `--cleanup` (ou `cleanup_after: true` dans la config) pour que la
VM soit arrêtée et supprimée automatiquement à la fin du PoC.

Les fichiers de travail (image cloud en cache, disques VDI, ISO seed)
sont écrits dans `poc/virtualbox/work/` (ignoré par git).

## Limites connues de ce PoC

- L'IP statique doit être choisie manuellement dans le sous-réseau du
  réseau host-only (pas de découverte automatique de l'IP attribuée).
- Une seule carte réseau (host-only) ; pas de bridge ni de NAT testés ici.
- Pas de gestion de plusieurs VMs en parallèle (un seul `config.yaml`).
- Le mot de passe est stocké en clair dans `config.yaml` (acceptable pour
  un PoC local, à revoir pour la version produit).
