# VM Auto-Install

Application web pour automatiser de bout en bout la création d'une machine
virtuelle : téléchargement de l'ISO/image, création du disque, installation
totalement automatisée (réseau, utilisateur, fuseau horaire...), sur
plusieurs hyperviseurs possibles — local (KVM/libvirt) ou distant (Proxmox
VE). Vous pilotez tout depuis un navigateur (Windows, Linux, macOS, peu
importe), l'appli elle-même tourne sur un serveur de gestion qui a accès
réseau à vos hyperviseurs.

## Architecture multi-hyperviseur

```
Navigateur (Windows, etc.)
        │  HTTP
        ▼
  Serveur d'app (FastAPI) ── targets.json (liste des hyperviseurs/connexions)
        │
        ├── driver "libvirt"  → virt-install en local/SSH
        └── driver "proxmox"  → API REST Proxmox (token), hyperviseur distant
```

Chaque "cible" (target) déclarée dans `data/targets.json` pointe vers un
hyperviseur précis. Le formulaire vous laisse choisir la cible au moment de
créer la VM ; l'appli route ensuite vers le bon driver. C'est la même
interface utilisateur quel que soit l'hyperviseur.

**Hyper-V, VMware, VirtualBox** : pas encore implémentés, mais
l'architecture est prête à les recevoir — voir `app/drivers/registry.py`
pour les pistes d'intégration (WinRM pour Hyper-V, pyvmomi pour VMware,
VBoxManage pour VirtualBox).

## Prérequis (sur le serveur qui héberge l'appli)

- Python 3.10+
- Pour piloter un hyperviseur **libvirt local** : `qemu-kvm`,
  `libvirt-daemon-system`, `virtinst` (`virt-install`/`qemu-img` dans le PATH)
- Pour piloter un hyperviseur **Proxmox distant** : rien de spécial, tout
  passe par l'API REST (juste `genisoimage`/`mkisofs`/`xorrisofs` si vous
  comptez déployer des VMs Windows)
- `genisoimage` (ou `mkisofs`/`xorrisofs`) — nécessaire pour les
  installations Windows (génération de l'ISO contenant `autounattend.xml`)

```bash
sudo apt install qemu-kvm libvirt-daemon-system virtinst genisoimage
```

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configurer les cibles d'hébergement (hyperviseurs)

```bash
cp data/targets.example.json data/targets.json
```

Éditez `data/targets.json` (jamais commité — il contient des secrets) :

```jsonc
[
  { "id": "local-kvm", "label": "KVM local", "type": "libvirt",
    "libvirt_uri": "qemu:///system" },

  { "id": "proxmox-prod", "label": "Cluster Proxmox", "type": "proxmox",
    "proxmox_host": "192.168.1.10", "proxmox_node": "pve1",
    "proxmox_token_id": "root@pam!vm-autoinstall",
    "proxmox_token_secret": "...", "proxmox_verify_ssl": false,
    "proxmox_iso_storage": "local", "proxmox_disk_storage": "local-lvm",
    "proxmox_snippets_storage": "local", "proxmox_bridge": "vmbr0" }
]
```

### Créer le token API Proxmox

Dans l'interface Proxmox : *Datacenter → Permissions → API Tokens → Add*.
Donnez-lui le rôle `PVEVMAdmin` (ou `Administrator`) sur `/`. Récupérez
`user@realm!tokenid` et le secret affiché une seule fois.

### Stockages requis côté Proxmox

- `proxmox_iso_storage` : un stockage avec le contenu "ISO image" activé.
- `proxmox_disk_storage` : un stockage supportant le contenu **"Import"**
  (Proxmox VE ≥ 8.1, ex: stockage `dir`/NFS) — utilisé pour importer les
  images cloud Linux sans accès SSH.
- `proxmox_snippets_storage` (optionnel) : un stockage avec le contenu
  "Snippets" activé. Sans lui, les VMs Linux sur Proxmox auront bien
  utilisateur/mot de passe/réseau configurés via cloud-init, mais pas la
  locale/le clavier/le fuseau horaire (limitation des champs cloud-init
  natifs de Proxmox).

## Lancement

```bash
export VM_AUTOINSTALL_PUBLIC_URL="http://<IP_LAN_DU_SERVEUR_APP>:8000"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Ouvrez `http://<IP_LAN_DU_SERVEUR_APP>:8000` depuis n'importe quel
navigateur (Windows compris), choisissez la cible d'hébergement et le
profil OS, remplissez le formulaire et lancez l'installation. La page de
suivi affiche les logs en temps réel.

**Important (cible libvirt uniquement)** : `VM_AUTOINSTALL_PUBLIC_URL` doit
être une adresse joignable depuis la VM en cours d'installation, pas
`localhost` — c'est cette URL que l'installeur va interroger pendant le
boot pour récupérer le fichier de réponse (preseed/kickstart/autoinstall).
Pour une cible Proxmox cette URL n'est pas utilisée (le réseau passe par
l'API et le cloud-init natif de Proxmox).

## Profils disponibles

| Profil        | OS                       | Mécanisme sur libvirt   | Mécanisme sur Proxmox       |
|---------------|--------------------------|--------------------------|------------------------------|
| `debian12`    | Debian 12 (netinst)      | preseed                  | image cloud + cloud-init     |
| `ubuntu24.04` | Ubuntu 24.04 LTS Server  | cloud-init autoinstall   | image cloud + cloud-init     |
| `rocky9`      | Rocky Linux 9 (minimal)  | kickstart                | image cloud + cloud-init     |
| `windows`     | Windows (ISO fournie)    | autounattend.xml         | autounattend.xml (ISO upload)|

Les URLs (ISO ou image cloud) sont définies dans `app/profiles.py` et
pointent vers une version précise ; mettez-les à jour si la release n'est
plus disponible. Pour Windows, fournissez le chemin local d'une ISO déjà
téléchargée (pas de téléchargement automatique, Microsoft ne fournit pas de
lien stable téléchargeable sans interaction).

## Limites connues

- Le mot de passe Windows est stocké en clair dans `autounattend.xml`
  (limitation du format Microsoft) — l'ISO générée est à protéger/supprimer
  après usage.
- Sur libvirt, `virt-install` est lancé avec `--noautoconsole` : le statut
  "running" signifie que l'installation automatisée a démarré, pas qu'elle
  est terminée. Suivez la progression avec `virsh console <nom_vm>` ou un
  visualiseur VNC. Sur Proxmox, suivez la progression depuis l'interface
  Proxmox (console noVNC de la VM).
- Sur Proxmox, sans `proxmox_snippets_storage` configuré, la
  locale/clavier/fuseau horaire ne sont pas appliqués sur les VMs Linux.
- L'import d'image cloud côté Proxmox nécessite PVE ≥ 8.1 et un stockage
  supportant le contenu "Import".
- Les jobs sont stockés en mémoire (perdus si l'application redémarre).
- Hyper-V, VMware et VirtualBox ne sont pas encore implémentés (voir
  `app/drivers/registry.py`).
