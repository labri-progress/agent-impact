# code/aie/utils/parallel.py
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Iterable, List

def run_parallel(
    func: Callable,
    items: Iterable,
    max_workers: int = 10
) -> List:
    """
    Runs a function in parallel for a list of items using a ThreadPoolExecutor.

    Args:
        func: The function to execute.
        items: An iterable of items to pass to the function.
        max_workers: The maximum number of threads to use.

    Returns:
        A list of results from the function calls.
    """
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # The function is expected to take a single dictionary argument
        futures = [executor.submit(func, item) for item in items]
        
        for i, future in enumerate(as_completed(futures), 1):
            try:
                result = future.result()
                results.append(result)
                # Simple progress indication
                print(f"Processed {i}/{len(items)}: {result.get('url', '')} -> {result.get('status', '')}")
            except Exception as e:
                print(f"An error occurred for an item: {e}")
                # Optionally log the item that caused the error
                # Find which item corresponds to the future if needed
    return results
