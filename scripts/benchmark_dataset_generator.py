import argparse
import os
import random
from pathlib import Path
from typing import List


def generate_synthetic_invoices(
    target_dir: Path,
    total_files: int = 100_000,
    num_subfolders: int = 200,
    duplicate_ratio: float = 0.05,
    seed: int = 42,
) -> List[str]:
    """
    Generate synthetic zero-byte invoice files across nested subdirectories.
    """
    random.seed(seed)
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    print(f"Creating {num_subfolders} nested subfolder paths in {target_dir}...")
    subfolders: List[Path] = []
    years = ["2023", "2024", "2025", "2026"]
    departments = ["Finance", "Procurement", "Legal", "Operations", "Logistics", "IT_Hardware"]
    regions = ["NorthAmerica", "Europe", "APAC", "LATAM"]

    for i in range(num_subfolders):
        y = random.choice(years)
        d = random.choice(departments)
        r = random.choice(regions)
        sub = target_dir / y / d / r / f"batch_{i:04d}"
        sub.mkdir(parents=True, exist_ok=True)
        subfolders.append(sub)

    ext_distribution = [
        (".pdf", 0.60),
        (".xlsx", 0.28),
        (".xls", 0.08),
        (".xlsm", 0.04),
    ]

    def pick_ext() -> str:
        r = random.random()
        cumulative = 0.0
        for ext, weight in ext_distribution:
            cumulative += weight
            if r <= cumulative:
                return ext
        return ".pdf"

    print(f"Generating {total_files:,} invoice file entries...")
    created_count = 0
    generated_names = []

    # Pre-generate duplicate invoice numbers pool
    num_duplicates = int(total_files * duplicate_ratio)
    duplicate_stems = [f"INV-DUP-2026-{i:05d}" for i in range(num_duplicates)]

    for i in range(total_files):
        ext = pick_ext()

        if i < num_duplicates:
            # First copy of duplicate: placed in folder A
            stem = duplicate_stems[i]
            folder = subfolders[i % len(subfolders)]
        elif i < num_duplicates * 2:
            # Second copy of duplicate: placed in distinct folder B
            dup_idx = i - num_duplicates
            stem = duplicate_stems[dup_idx]
            folder = subfolders[(dup_idx + 1) % len(subfolders)]
        else:
            # Unique invoice numbers
            stem = f"INV-2026-{i:07d}"
            folder = subfolders[i % len(subfolders)]

        filename = f"{stem}{ext}"
        filepath = folder / filename

        with open(filepath, "wb") as f:
            pass

        created_count += 1
        if created_count % 25000 == 0:
            print(f"  ...created {created_count:,} / {total_files:,} files")

    print(f"Successfully generated {created_count:,} synthetic invoice files.")
    return [str(folder) for folder in subfolders]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic invoice benchmark dataset")
    parser.add_argument("--dir", type=str, default="benchmark_data/synthetic_100k", help="Target directory")
    parser.add_argument("--count", type=int, default=100000, help="Total number of files to generate")
    args = parser.parse_args()

    generate_synthetic_invoices(Path(args.dir), total_files=args.count)
