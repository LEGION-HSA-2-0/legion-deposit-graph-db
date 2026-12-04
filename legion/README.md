# LEGION scan inventory

Open the [Deposit database template](LEGION_Scan_Inventory_Template.json) as a JSON data source in Deposit. It contains the project classes, descriptors, relationships, four mapping rules and two saved queries. The template has zero scan records. Keep a working copy in its own folder when adding records.

The inventory query displays filename, folder, dataset, Drive path, file type, duplicate pair, notes, format and Drive link. A Drive ID identifies a particular stored copy. MD5 and byte count identify matching file contents. A release can use content from a scan even when its distributed file has been re-encoded. The graph preserves these distinctions and the documented source-to-release relationships. The mapping uses CIDOC CRM 7.1.3 and the CRMdig D1 Digital Object class.

## Open the LEGION view on macOS

Use Python 3.10, Graphviz and the Python packages Deposit, Deposit GUI 1.6.54, PyGraphviz and PySide6. From a checkout of this fork, the following commands prepare an environment on a Mac with Homebrew and the Xcode command line tools.

```sh
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
brew install graphviz
CFLAGS="-I$(brew --prefix graphviz)/include" LDFLAGS="-L$(brew --prefix graphviz)/lib" python -m pip install 'pygraphviz>=1.13,<2'
SETUPTOOLS_SCM_PRETEND_VERSION_FOR_DEPOSIT=1.6.64 python -m pip install . 'deposit_gui @ git+https://github.com/demjanp/deposit_gui.git@1.6.54'
python legion/project_view.py legion/LEGION_Scan_Inventory_Template.json
```

To open an existing LEGION inventory, pass its JSON file to the launcher or run `python legion/project_view.py` and select the file. The table opens with the saved nine-column query. Select a row and open **Graph** to inspect its folder, digital content, identifier and recorded dataset use.

For a populated inventory, open **Images** and select the local Google Drive folder containing `Meine Ablage` as recorded in the inventory paths. Previews use JPEG, TIFF, HEIC or the first page of a PDF. The renderer verifies the source file against its recorded byte count and MD5 before caching a thumbnail. Double-clicking a gallery entry opens the corresponding Drive link. A local `alternates.json` next to the launcher can supply a second source path for the same content. Each key is the original Drive ID and each value is a two-element array containing the alternate ID and its path relative to the Drive folder.
