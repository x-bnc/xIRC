# Catálogo de plugins de xIRC

[English](README.md) · **Español**

Esta carpeta es un catálogo listo para publicar. xIRC lo lee desde
*Plugins → Catálogo…* (dirección configurable en *Preferencias → Avanzado*).

Para publicarlo:

1. Crea un repositorio público (por defecto xIRC busca `github.com/x-bnc/xirc-plugins`, rama `main`).
2. Sube el contenido de esta carpeta.
3. Cada vez que añadas o cambies un plugin, regenera el índice:

   ```sh
   python scripts/build_catalog.py plugins-catalog https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/ > plugins-catalog/index.json
   ```

xIRC solo instala un plugin si su suma sha256 coincide con la del índice y si declara exactamente los
permisos que muestra el catálogo. Revisa el código de cada plugin antes de añadirlo: los plugins en Python
se ejecutan con los permisos del usuario.
