import csv
import sys

def read_csv_column(filename):
    with open(filename, newline='', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        return [row[0].strip() for row in reader if row]
    
def read_csv_column_named(filename, column_name):
    results = []
    with open(filename, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        if column_name not in reader.fieldnames:
            raise ValueError(f"Column '{column_name}' not found in {filename}. Available columns: {reader.fieldnames}")
        for row in reader:
            value = row.get(column_name, "").strip()
            if value:
                results.append(value)
    return results


def write_csv_column(filename, rows):
    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        for row in rows:
            writer.writerow([row])

def encode_repo_from_url(url):
    """
    Converts:
    https://github.com/owner/repo ➜ owner-repo_files
    """
    if "github.com/" not in url:
        raise ValueError(f"Not a GitHub URL: {url}")
    path = url.strip().split("github.com/")[-1]
    parts = path.strip("/").split("/")
    if len(parts) < 2:
        raise ValueError(f"Invalid GitHub repo URL: {url}")
    owner, repo = parts[0], parts[1]
    return f"{owner}-{repo}_files"

def encode_list_from_urls(url_list):
    return [encode_repo_from_url(u) for u in url_list]

def add_files_to_list_from_urls(url_list):
    return [f'{u}_files' for u in url_list]

def filter_repos(large_set, small_subset, other_list):
    large_set = set(large_set)
    small_subset = set(small_subset)
    other_list = set(other_list)
    return sorted(other_list & large_set - small_subset)

def main():
    if len(sys.argv) != 5:
        print(f"Usage: python {sys.argv[0]} large_set.csv small_subset.csv other_list.csv output.csv")
        sys.exit(1)

    large_set_file = sys.argv[1]
    small_subset_file = sys.argv[2]
    other_list_file = sys.argv[3]
    output_file = sys.argv[4]

    # Read inputs
    large_set_urls = read_csv_column_named(large_set_file,'github_url')
    small_subset = read_csv_column_named(small_subset_file, 'repo_name')
    other_list_urls = read_csv_column_named(other_list_file, 'repo_name')

    # Convert large_set and other_list from URLs to _files format
    large_set_encoded = encode_list_from_urls(large_set_urls)
    other_list_encoded = add_files_to_list_from_urls(other_list_urls)
    # small_subset is already in _files format

    # Filtering in _files space
    filtered = filter_repos(large_set_encoded, set(small_subset), other_list_encoded)

    # Write output
    write_csv_column(output_file, filtered)
    print(f"Filtered repos written to {output_file}")

if __name__ == "__main__":
    main()
