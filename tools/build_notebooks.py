"""Convert synapse/notebooks/*.py (cells split by '# %%') into importable Synapse .ipynb files."""
import json, glob, os, re

# Convert a cell-delimited .py script into a Synapse .ipynb notebook
def convert(path):
    src = open(path).read()
    parts = re.split(r"^# %%(.*)$", src, flags=re.M)
    cells = []
    header = parts[0].strip()
    for i in range(1, len(parts), 2):
        tag, body = parts[i].strip(), parts[i + 1].strip("\n")
        if tag.startswith("[markdown]"):
            lines = [l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.splitlines()]
            cells.append({"cell_type": "markdown", "metadata": {}, "source": [l + "\n" for l in lines]})
        else:
            meta = {"tags": ["parameters"]} if tag.startswith("[parameters]") else {}
            cells.append({"cell_type": "code", "metadata": meta, "execution_count": None,
                          "outputs": [], "source": [l + "\n" for l in body.splitlines()]})
    nb = {"nbformat": 4, "nbformat_minor": 2,
          "metadata": {"kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"},
                       "language_info": {"name": "python"}, "description": header.replace("# ", "")},
          "cells": cells}
    out = path.replace(".py", ".ipynb")
    json.dump(nb, open(out, "w"), indent=1)
    print("wrote", out, len(cells), "cells")

for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "synapse", "notebooks", "*.py"))):
    convert(f)
