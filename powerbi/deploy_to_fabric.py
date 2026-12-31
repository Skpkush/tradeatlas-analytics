"""Publish the Power BI model and report to a Microsoft Fabric workspace, with data read from OneLake.

Sign in first with ``az login``. Running it again updates the same items instead of adding new ones.
The local PBIP project is not changed.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

FABRIC_API = "https://api.fabric.microsoft.com/v1"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"
POWERBI_DIR = Path(__file__).resolve().parent
_LOCAL_SOURCE = re.compile(r'File\.Contents\(DataFolder & "\\([\w]+\.parquet)"\)')
_DATA_FOLDER = re.compile(r'^(expression DataFolder = ")[^"]*(")', re.MULTILINE)


def cloud_tmdl(text: str, data_url: str) -> str:
    """Rewrite local file paths in one TMDL file to OneLake addresses."""
    # One folder source needs one sign-in in Power BI; separate file addresses would need one each
    text = _LOCAL_SOURCE.sub(r'AzureStorage.DataLake(DataFolder){[Name="\1"]}[Content]', text)
    return _DATA_FOLDER.sub(lambda m: f"{m[1]}{data_url}{m[2]}", text)


def model_parts(data_url: str, root: Path = POWERBI_DIR / "TradeAtlas.SemanticModel") -> dict[str, bytes]:
    files = [root / "definition.pbism", *sorted((root / "definition").rglob("*.tmdl"))]
    return {
        f.relative_to(root).as_posix(): cloud_tmdl(f.read_bytes().decode("utf-8"), data_url).encode() for f in files
    }


def report_parts(model_id: str, root: Path = POWERBI_DIR / "TradeAtlas.Report") -> dict[str, bytes]:
    folders = (root / "definition", root / "StaticResources")
    files = sorted(f for folder in folders for f in folder.rglob("*") if f.is_file())
    parts = {f.relative_to(root).as_posix(): f.read_bytes() for f in files}
    connection = {
        "connectionString": None,
        "pbiServiceModelId": None,
        "pbiModelVirtualServerName": "sobe_wowvirtualserver",
        "pbiModelDatabaseName": model_id,
        "name": "EntityDataSource",
        "connectionType": "pbiServiceXmlaStyleLive",
    }
    parts["definition.pbir"] = json.dumps(
        {"version": "4.0", "datasetReference": {"byConnection": connection}}
    ).encode()
    return parts


def _token(resource: str) -> str:
    az = shutil.which("az")
    if az is None:
        raise SystemExit("Install the Azure CLI and run: az login")
    command = [az, "account", "get-access-token", "--resource", resource, "--query", "accessToken", "-o", "tsv"]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


class Fabric:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=120, headers={"Authorization": f"Bearer {_token('https://api.fabric.microsoft.com')}"})

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send one request and wait for it when Fabric runs it in the background."""
        response = self.http.request(method, f"{FABRIC_API}{path}", json=body)
        if response.is_error:
            raise SystemExit(f"{method} {path} failed ({response.status_code}): {response.text}")
        if response.status_code != 202:
            return response.json() if response.content else {}
        operation = response.headers["Location"]
        while True:
            time.sleep(min(int(response.headers.get("Retry-After", 3)), 10))
            state = self.http.get(operation).raise_for_status().json()
            if state["status"] == "Succeeded":
                result = self.http.get(f"{operation}/result")
                return result.json() if result.is_success and result.content else {}
            if state["status"] == "Failed":
                raise SystemExit(f"{method} {path} failed: {json.dumps(state.get('error'))}")

    def find(self, path: str, name: str) -> str | None:
        return next((i["id"] for i in self.call("GET", path)["value"] if i["displayName"] == name), None)

    def ensure(self, path: str, name: str, extra: dict[str, Any] | None = None) -> str:
        return self.find(path, name) or self.call("POST", path, {"displayName": name, **(extra or {})}).get("id") or self.find(path, name)

    def publish(self, path: str, name: str, parts: dict[str, bytes]) -> str:
        """Create an item from its definition, or update the one with the same name."""
        encoded = [
            {"path": p, "payload": base64.b64encode(c).decode(), "payloadType": "InlineBase64"} for p, c in parts.items()
        ]
        existing = self.find(path, name)
        if existing:
            self.call("POST", f"{path}/{existing}/updateDefinition", {"definition": {"parts": encoded}})
            return existing
        self.call("POST", path, {"displayName": name, "definition": {"parts": encoded}})
        return self.find(path, name)


def upload(files: list[Path], folder_url: str) -> None:
    headers = {"Authorization": f"Bearer {_token('https://storage.azure.com')}"}
    with httpx.Client(timeout=300, headers=headers) as http:
        for f in files:
            url, content = f"{folder_url}/{f.name}", f.read_bytes()
            http.put(url, params={"resource": "file"}).raise_for_status()
            http.patch(url, params={"action": "append", "position": 0}, content=content).raise_for_status()
            http.patch(url, params={"action": "flush", "position": len(content)}).raise_for_status()
            print(f"Uploaded {f.name} ({len(content):,} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", default="tradeatlas")
    parser.add_argument("--capacity-id", help="Fabric capacity for a new workspace")
    args = parser.parse_args()
    files = sorted((POWERBI_DIR / "data").glob("*.parquet"))
    if not files:
        raise SystemExit("No data to upload. Run: python -m powerbi.export_for_powerbi")

    fabric = Fabric()
    workspace = fabric.find("/workspaces", args.workspace)
    if workspace is None:
        if not args.capacity_id:
            raise SystemExit("The workspace does not exist yet. Pass --capacity-id to create it.")
        workspace = fabric.ensure("/workspaces", args.workspace, {"capacityId": args.capacity_id})
    lakehouse = fabric.ensure(f"/workspaces/{workspace}/lakehouses", "tradeatlas_lakehouse")
    data_url = f"{ONELAKE}/{workspace}/{lakehouse}/Files/powerbi"
    upload(files, data_url)
    for f in files:
        fabric.call(
            "POST",
            f"/workspaces/{workspace}/lakehouses/{lakehouse}/tables/{f.stem}/load",
            {
                "relativePath": f"Files/powerbi/{f.name}",
                "pathType": "File",
                "mode": "Overwrite",
                "formatOptions": {"format": "Parquet"},
            },
        )
        print(f"Loaded table {f.stem}")
    model = fabric.publish(f"/workspaces/{workspace}/semanticModels", "TradeAtlas", model_parts(data_url))
    print(f"Published model {model}")
    report = fabric.publish(f"/workspaces/{workspace}/reports", "TradeAtlas", report_parts(model))
    print(f"Report: https://app.powerbi.com/groups/{workspace}/reports/{report}")


if __name__ == "__main__":
    main()
