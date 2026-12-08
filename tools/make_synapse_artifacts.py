"""Wrap the .ipynb files / pipeline JSON in the Synapse artifact format used by `az synapse ... create --file`."""
import json, glob, os, sys
out = sys.argv[1]; pool = sys.argv[2]
os.makedirs(out, exist_ok=True)
root = os.path.join(os.path.dirname(__file__), "..", "synapse")
for f in sorted(glob.glob(os.path.join(root, "notebooks", "*.ipynb"))):
    nb = json.load(open(f)); name = os.path.basename(f)[:-6]
    art = {"name": name, "properties": {
        "nbformat": 4, "nbformat_minor": 2, "cells": nb["cells"],
        "metadata": {"language_info": {"name": "python"}, "a365ComputeOptions": None},
        "bigDataPool": {"referenceName": pool, "type": "BigDataPoolReference"},
        "sessionProperties": {"driverMemory": "28g", "driverCores": 4, "executorMemory": "28g",
                              "executorCores": 4, "numExecutors": 2}}}
    json.dump(art, open(os.path.join(out, name + ".json"), "w"))
    print("notebook artifact", name)
p = json.load(open(os.path.join(root, "pipelines", "pl_retail_lake_to_dw.json")))
for a in p["properties"]["activities"]:
    if a["type"] == "SynapseNotebook":
        a["typeProperties"]["sparkPool"]["referenceName"] = pool
json.dump({"properties": p["properties"]}, open(os.path.join(out, "pipeline.json"), "w"))
print("pipeline artifact")
