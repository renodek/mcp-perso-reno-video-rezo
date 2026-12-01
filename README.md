# mcp-perso-reno-video-rezo

Serveur MCP personnalisé de RENEL (`renel-images-mcp`) et son template Remotion de motion design.

- `mcp/` : server.py (génération d'images via Hermes, voix off Eleven v4 / Piper, commentaires Facebook,
  envoi Postiz Cloud, outils `generer_image`, `rendre_video`, `envoyer_vers_postiz`, `etat_service`, …)
  + unité systemd + exemple de `.env` (aucune valeur réelle ici).
- `video/` : template Remotion `PostRenel` (presets d'animation dans `src/anim.ts`, parallaxe 3 plans,
  particules à graine fixe, 4 transitions rotatives, sous-titres karaoké, bibliothèque sfx normalisée,
  ducking musique et calage des transitions sur les temps forts — détectés par aubioonset quand une
  piste est déposée dans `video/public/musique/`).

Secrets : jamais committés. Sur le serveur : `/opt/renel-images-mcp/.env` (chmod 600) — copier
`mcp/.env.example` et remplir. Déploiement : `mcp/` dans `/opt/renel-images-mcp`, `video/` dans
`/opt/renel-videos` (npm install), service `systemctl restart renel-images-mcp`.
