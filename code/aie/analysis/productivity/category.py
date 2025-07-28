from aie.io import csv as csv_utils


class CommitCategoryManager:
    """Manages commit categories from a CSV file."""

    def __init__(self, csv_path: str = None):
        self.categories = {}
        self.default_category = "default"
        if csv_path:
            self.load_categories(csv_path)

    def load_categories(self, csv_path: str):
        try:
            data = csv_utils.read_csv(csv_path)
            if not data:
                return

            headers = data[0].keys()
            commit_col = next((h for h in headers if 'commit' in h.lower(
            ) or 'hash' in h.lower()), list(headers)[0])
            category_col = next((h for h in headers if 'category' in h.lower(
            ) or 'type' in h.lower()), list(headers)[1])

            for row in data:
                commit_hash = row.get(commit_col, "").strip()
                category = row.get(category_col, "").strip().lower()
                if commit_hash and category:
                    self.categories[commit_hash] = category
            print(
                f"Loaded {len(self.categories)} commit categories from {csv_path}")
        except Exception as e:
            print(f"Warning: Error loading categories file {csv_path}: {e}")

    def get_category(self, commit_hash: str) -> str:
        return self.categories.get(commit_hash, self.default_category)
