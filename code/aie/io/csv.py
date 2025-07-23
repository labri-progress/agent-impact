# code/aie/io/csv.py
import csv
from typing import List, Dict, Any

def read_csv_column(file_path: str, column_index: int = 0) -> List[str]:
    """Reads a single column from a CSV file by its index."""
    with open(file_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        return [row[column_index].strip() for row in reader if row]

def read_csv_column_named(file_path: str, column_name: str) -> List[str]:
    """Reads a single column from a CSV file by its header name."""
    results = []
    with open(file_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        if column_name not in reader.fieldnames:
            raise ValueError(f"Column '{column_name}' not found in {file_path}. Available columns: {reader.fieldnames}")
        for row in reader:
            value = row.get(column_name, "").strip()
            if value:
                results.append(value)
    return results

def write_csv_column(file_path: str, data: List[str]):
    """Writes a list of strings to a single-column CSV file."""
    with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        for item in data:
            writer.writerow([item])

def read_csv(file_path: str, expect_headers: bool = True) -> List[Dict] | List[List]:
    """
    Reads a CSV file into a list of dictionaries or a list of lists.
    """
    with open(file_path, newline='', encoding='utf-8') as csvfile:
        if expect_headers:
            return [row for row in csv.DictReader(csvfile)]
        else:
            return [row for row in csv.reader(csvfile)]

def write_csv(file_path: str, data: List[Dict] | List[List], headers: List[str] = None):
    """
    Writes data to a CSV file. If data is a list of dicts, headers are taken from keys.
    If data is a list of lists, headers must be provided.
    """
    if not data:
        return

    with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
        if isinstance(data[0], dict):
            headers = headers or data[0].keys()
            writer = csv.DictWriter(csvfile, fieldnames=headers)
            writer.writeheader()
            writer.writerows(data)
        else:
            if not headers:
                raise ValueError("Headers must be provided for a list of lists.")
            writer = csv.writer(csvfile)
            writer.writerow(headers)
            writer.writerows(data)
