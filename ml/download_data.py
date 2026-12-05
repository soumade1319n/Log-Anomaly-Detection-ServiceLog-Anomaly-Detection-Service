"""Download the official Loghub HDFS_v1 dataset from Zenodo."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

import requests
from tqdm import tqdm

ZENODO_HDFS_V1_URL = "https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1"


def download_hdfs_v1(dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / "HDFS_v1.zip"

    if not zip_path.exists():
        print(f"Downloading HDFS_v1 from {ZENODO_HDFS_V1_URL}...")
        with requests.get(ZENODO_HDFS_V1_URL, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            with (
                open(zip_path, "wb") as f,
                tqdm(total=total, unit="B", unit_scale=True, desc="HDFS_v1.zip") as bar,
            ):
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        bar.update(len(chunk))
    else:
        print(f"Archive already exists at {zip_path}")

    print(f"Extracting {zip_path} to {dest_dir}...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_dir)

    print("Download and extraction complete.")
    return dest_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Loghub HDFS_v1 dataset")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/HDFS_v1"),
        help="Destination directory for HDFS_v1 files",
    )
    args = parser.parse_args()
    download_hdfs_v1(args.out_dir)


if __name__ == "__main__":
    main()

