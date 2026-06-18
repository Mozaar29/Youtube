# VM Auto-Install

Application web pour automatiser de bout en bout la création d'une machine
virtuelle KVM/libvirt : téléchargement de l'ISO, création du disque,
installation totalement automatisée (réseau, utilisateur, fuseau horaire...)
via un fichier de réponse (preseed, kickstart, cloud-init autoinstall ou
autounattend.xml selon l'OS).

## Prérequis (sur l'hôte)

- Linux avec KVM/QEMU et libvirt (`qemu-kvm`, `libvirt-daemon-system`, `virtinst`)
- `virt-install` et `qemu-img` dans le PATH
- `genisoimage` (ou `mkisofs`/`xorrisofs`) — uniquement nécessaire pour les
  installations Windows (génération de l'ISO contenant `autounattend.xml`)
- Python 3.10+

```bash
sudo apt install qemu-kvm libvirt-daemon-system virtinst genisoimage
```

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Lancement

```bash
export VM_AUTOINSTALL_PUBLIC_URL="http://<IP_LAN_DE_L_HOTE>:8000"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Ouvrez `http://<IP_LAN_DE_L_HOTE>:8000` dans un navigateur, remplissez le
formulaire (profil OS, ressources, identifiants, réseau invité) et lancez
l'installation. La page de suivi affiche les logs en temps réel.

**Important** : `VM_AUTOINSTALL_PUBLIC_URL` doit être une adresse joignable
depuis la VM en cours d'installation (l'adresse IP de l'hôte sur le réseau
libvirt), pas `localhost` — c'est cette URL que l'installeur va interroger
pendant le boot pour récupérer le fichier de réponse.

## Profils disponibles

| Profil       | OS                          | Mécanisme              |
|--------------|------------------------------|------------------------|
| `debian12`   | Debian 12 (netinst)          | preseed                |
| `ubuntu24.04`| Ubuntu 24.04 LTS Server      | cloud-init autoinstall |
| `rocky9`     | Rocky Linux 9 (minimal)      | kickstart               |
| `windows`    | Windows (ISO fournie)        | autounattend.xml       |

Les URLs d'ISO sont définies dans `app/profiles.py` et pointent vers une
version précise ; mettez-les à jour si la release n'est plus disponible.
Pour Windows, fournissez le chemin local d'une ISO déjà téléchargée (pas de
téléchargement automatique, Microsoft ne fournit pas de lien stable
téléchargeable sans interaction).

## Limites connues

- Le mot de passe Windows est stocké en clair dans `autounattend.xml`
  (limitation du format Microsoft) — l'ISO générée est à protéger/supprimer
  après usage.
- `virt-install` est lancé avec `--noautoconsole` : le statut "running"
  signifie que l'installation automatisée a démarré, pas qu'elle est
  terminée. Suivez la progression avec `virsh console <nom_vm>` ou un
  visualiseur VNC.
- Les jobs sont stockés en mémoire (perdus si l'application redémarre).
