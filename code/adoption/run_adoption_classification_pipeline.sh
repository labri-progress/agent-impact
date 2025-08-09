#!/bin/bash
#
# Orchestrates the AI adoption level classification pipeline.
#
# This script first clones or updates a set of repositories based on a manifest,
# then runs a classification analysis on the successful clones to determine their
# level of AI adoption based on file and commit history.
#
# Usage:
#   ./run_adoption_classification_pipeline.sh [options] <input_manifest.csv> <output_directory>
#
# Options:
#   --analysis-only          Skip cloning, requires --cloned-manifest.
#   --cloned-manifest <path> Path to a manifest of already-cloned repos (used with --analysis-only).
#   --update-repos           Update existing repositories to their latest version.
#   --shallow-since <DATE>   Perform a shallow clone since a specific date (e.g., 2023-01-01).
#   --max-workers <N>        Number of parallel workers to use for cloning and analysis.
#   --help                   Show this help message.

set -e
set -o pipefail

# --- Default Configuration ---
AI_PATTERNS="config/ai_authors.csv"
BOT_PATTERNS="config/bots.csv"
SHALLOW_SINCE="2024-08-01"
MAX_WORKERS=$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)
UPDATE_REPOS=false
ANALYSIS_ONLY=false
ENSURE_CLONES=false
CLONED_MANIFEST_PATH=""

# --- Helper Functions ---
show_help() {
    echo "Usage: $0 [options] <input_manifest.csv> <output_directory>"
    echo ""
    echo "Orchestrates the AI adoption level classification pipeline."
    echo ""
    echo "Arguments:"
    echo "  input_manifest.csv  Path to the manifest CSV with file-based adoption metrics."
    echo "  output_directory    The base directory for all pipeline outputs."
    echo ""
    echo "Options:"
    echo "  --analysis-only          Skip cloning, requires --cloned-manifest."
    echo "  --cloned-manifest <path> Path to a manifest of already-cloned repos."
    echo "  --ensure-clones          Verify and clone missing repos before analysis."
    echo "  --update-repos           Update existing repositories to their latest version."
    echo "  --shallow-since <DATE>   Shallow clone since a date (default: 2024-08-01)."
    echo "  --max-workers <N>        Number of parallel workers (default: system core count)."
    echo "  --help                   Display this help message and exit."
}

# --- Argument Parsing ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        --analysis-only)
            ANALYSIS_ONLY=true
            shift
            ;;
        --cloned-manifest)
            CLONED_MANIFEST_PATH="$2"
            shift 2
            ;;
        --ensure-clones)
            ENSURE_CLONES=true
            shift
            ;;
        --update-repos)
            UPDATE_REPOS=true
            shift
            ;;
        --shallow-since)
            SHALLOW_SINCE="$2"
            shift 2
            ;;
        --max-workers)
            MAX_WORKERS="$2"
            shift 2
            ;;
        --help)
            show_help
            exit 0
            ;;
        -*)
            echo "Unknown option: $1"
            show_help
            exit 1
            ;;
        *)
            # Positional arguments
            if [ -z "$INPUT_MANIFEST" ]; then
                INPUT_MANIFEST="$1"
            elif [ -z "$OUTPUT_DIR" ]; then
                OUTPUT_DIR="$1"
            else
                echo "Unknown argument: $1"
                show_help
                exit 1
            fi
            shift
            ;;
    esac
done

# --- Argument Validation ---
if [ -z "$INPUT_MANIFEST" ] || [ -z "$OUTPUT_DIR" ]; then
    echo "Error: Missing required arguments."
    show_help
    exit 1
fi
if [ "$ANALYSIS_ONLY" = true ] && [ -z "$CLONED_MANIFEST_PATH" ]; then
    echo "Error: --analysis-only requires --cloned-manifest to be set."
    show_help
    exit 1
fi

# --- Pipeline Configuration ---
CLONE_DIR="$OUTPUT_DIR/clones"
MERGED_MANIFEST="$OUTPUT_DIR/merged_for_analysis.csv"
FINAL_OUTPUT_CSV="$OUTPUT_DIR/adoption_classification.csv"
ANALYSIS_INPUT_MANIFEST="" # This will be set based on the mode

mkdir -p "$OUTPUT_DIR" "$CLONE_DIR"

# --- Pipeline Execution ---
echo "Starting AI Adoption Classification Pipeline..."
echo "Output directory: $OUTPUT_DIR"
echo "-------------------------------------------"

if [ "$ANALYSIS_ONLY" = true ]; then
    echo "Step 1: Analysis-only mode enabled. Merging manifests..."
    python3 productivity/merge_manifests.py \
        "$INPUT_MANIFEST" \
        "$CLONED_MANIFEST_PATH" \
        "$MERGED_MANIFEST"
    ANALYSIS_INPUT_MANIFEST="$MERGED_MANIFEST"
    echo "Step 1 complete. Merged manifest is at: $MERGED_MANIFEST"
else
    # --- Step 1: Clone Repositories ---
    echo "Step 1: Cloning/updating repositories..."
    CLONE_SCRIPT="productivity/clone_repos.py"
    CLONED_REPOS_MANIFEST="$OUTPUT_DIR/cloned_repos_for_classification.csv"
    CLONE_OPTIONS=""
    if [ "$UPDATE_REPOS" = true ]; then
        CLONE_OPTIONS="--update"
    fi

    python3 "$CLONE_SCRIPT" "$INPUT_MANIFEST" "$CLONE_DIR" \
        --output-manifest "$CLONED_REPOS_MANIFEST" \
        --max-workers "$MAX_WORKERS" \
        --shallow-since "$SHALLOW_SINCE" \
        --deepen-for-analysis \
        $CLONE_OPTIONS

    echo "Step 1 complete. Manifest of successful clones is at: $CLONED_REPOS_MANIFEST"
    ANALYSIS_INPUT_MANIFEST="$CLONED_REPOS_MANIFEST"
fi

echo "-------------------------------------------"

# --- Step 2: (Optional) Ensure All Repositories Are Cloned ---
if [ "$ENSURE_CLONES" = true ]; then
    echo "Step 2: --ensure-clones enabled. Verifying all repositories are present..."
    ENSURE_SCRIPT="adoption/ensure_repos_cloned.py"
    ENSURED_CLONED_MANIFEST="$OUTPUT_DIR/ensured_clones.csv"

    python3 "$ENSURE_SCRIPT" \
        "$ANALYSIS_INPUT_MANIFEST" \
        "$ENSURED_CLONED_MANIFEST" \
        --clones-dir "$CLONE_DIR" \
        --max-workers "$MAX_WORKERS"
    
    ANALYSIS_INPUT_MANIFEST="$ENSURED_CLONED_MANIFEST"
    echo "Step 2 complete. Verified manifest is at: $ANALYSIS_INPUT_MANIFEST"
    echo "-------------------------------------------"
else
    echo "Step 2: --ensure-clones not specified. Skipping verification."
    echo "-------------------------------------------"
fi


# --- Step 3: Run Classification Analysis ---
echo "Step 3: Running adoption classification analysis..."
ANALYSIS_SCRIPT="adoption/run_adoption_classification.py"

if [ ! -s "$ANALYSIS_INPUT_MANIFEST" ]; then
    echo "Warning: Input manifest for analysis is empty."
    echo "Skipping analysis step."
    # Create an empty output file to signify completion
    touch "$FINAL_OUTPUT_CSV"
else
    python3 "$ANALYSIS_SCRIPT" \
        "$ANALYSIS_INPUT_MANIFEST" \
        "$FINAL_OUTPUT_CSV" \
        --ai-patterns "$AI_PATTERNS" \
        --bot-patterns "$BOT_PATTERNS" \
        --max-workers "$MAX_WORKERS"
fi

echo "Step 3 complete."
echo "-------------------------------------------"
echo "✅ AI Adoption Classification Pipeline finished successfully."
echo "Final results are in '$FINAL_OUTPUT_CSV'."
