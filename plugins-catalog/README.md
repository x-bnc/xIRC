# xIRC plugin catalog

**English** · [Español](README.es.md)

This folder is a catalog ready to publish. xIRC reads it from *Plugins → Catalog…* (the address can be changed in
*Preferences → Advanced*).

To publish it:

1. Create a public repository (by default xIRC looks for `github.com/x-bnc/xirc-plugins`, branch `main`).
2. Upload the contents of this folder.
3. Every time you add or change a plugin, regenerate the index:

   ```sh
   python scripts/build_catalog.py plugins-catalog https://raw.githubusercontent.com/x-bnc/xirc-plugins/main/ > plugins-catalog/index.json
   ```

xIRC only installs a plugin if its sha256 sum matches the index and if it declares exactly the permissions the
catalog shows. Review the code of every plugin before adding it: Python plugins run with the user's permissions.
