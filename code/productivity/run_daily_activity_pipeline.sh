#!/bin/bash
#
# Orchestrates the daily developer activity analysis pipeline.
#
# This script manages cloning/updating repositories and then running the analysis.
# It can start from a CSV of repository URLs or use an existing directory of clones.
#
# Usage:
#   ./run_daily_activity_pipeline.sh [options] <input_source> <output_directory>
#
# Options:
#   --skip-cloning      Assume repositories are already in <input_source> directory.
#   --update-repos      Update existing repositories to their latest version before analysis.
#   --no-analysis       Only run the cloning/updating step, skip the analysis.
#   --help              Show this help message.

set -e

# --- Default Configuration ---
AI_PATTERNS="config/ai_authors.csv"
BOT_PATTERNS="config/bots.csv"
START_DATE="2025-05-01"
END_DATE="2025-07-01"
COMPARISON_DATE="2025-06-01"
MAX_WORKERS=8
SKIP_CLONING=false
UPDATE_REPOS=false
NO_ANALYSIS=false

# --- Helper Functions ---
show_help() {
    echo "Usage: $0 [options] <input_source> <output_directory>"
    echo ""
    echo "Orchestrates the daily developer activity analysis pipeline."
    echo ""
    echo "Arguments:"
    echo "  input_source      Path to a CSV file with 'github_url' column, or a directory"
    echo "                    of cloned repos if --skip-cloning is used."
    echo "  output_directory  The base directory for all pipeline outputs."
    echo ""
    echo "Options:"
    echo "  --skip-cloning    Skip the cloning step. 'input_source' must be a directory"
    echo "                    of already cloned repositories."
    echo "  --update-repos    Update existing repositories to their latest version before analysis."
    echo "                    Works with or without --skip-cloning."
    echo "  --no-analysis     Only run the cloning/updating step, skip the analysis."
    echo "  --help            Display this help message and exit."
}

# --- Argument Parsing ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        --skip-cloning)
            SKIP_CLONING=true
            shift
            ;;
        --update-repos)
            UPDATE_REPOS=true
            shift
            ;;
        --no-analysis)
            NO_ANALYSIS=true
            shift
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
            if [ -z "$INPUT_SOURCE" ]; then
                INPUT_SOURCE="$1"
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
if [ -z "$INPUT_SOURCE" ] || [ -z "$OUTPUT_DIR" ]; then
    echo "Error: Missing required arguments."
    show_help
    exit 1
fi

# --- Pipeline Configuration ---
REPOS_DIR="$OUTPUT_DIR/repos"

# --- Pipeline Execution ---
echo "Starting Daily Activity Analysis Pipeline..."
echo "Output directory:   $OUTPUT_DIR"
echo "-------------------------------------------"

# Ensure the output directories exist
mkdir -p "$OUTPUT_DIR"

# --- Step 1: Prepare Repositories ---
if [ "$SKIP_CLONING" = true ]; then
    echo "Step 1: Using existing repositories from '$INPUT_SOURCE'."
    REPOS_DIR="$INPUT_SOURCE"
    if [ ! -d "$REPOS_DIR" ]; then
        echo "Error: With --skip-cloning, the input source must be a directory."
        exit 1
    fi

    if [ "$UPDATE_REPOS" = true ]; then
        echo "Updating repositories in '$REPOS_DIR'..."
        for repo in "$REPOS_DIR"/*;
        do
            if [ -d "$repo/.git" ]; then
                echo "Pulling latest changes for $repo"
                (cd "$repo" && git pull)
            fi
        done
        echo "Update complete."
    fi
else
    mkdir -p "$REPOS_DIR"
    echo "Step 1: Cloning/updating repositories..."
    if [ ! -f "$INPUT_SOURCE" ]; then
        echo "Error: Input file not found at '$INPUT_SOURCE'"
        exit 1
    fi

    CLONE_SCRIPT="productivity/clone_repos.py"
    CLONE_OPTIONS=""
    if [ "$UPDATE_REPOS" = true ]; then
        CLONE_OPTIONS="--update"
    fi

    # python3 "$CLONE_SCRIPT" "$INPUT_SOURCE" "$REPOS_DIR" --max-workers "$MAX_WORKERS" --deepen-for-analysis $CLONE_OPTIONS
    python3 "$CLONE_SCRIPT" "$INPUT_SOURCE" "$REPOS_DIR" --max-workers "$MAX_WORKERS" --shallow-since "$START_DATE" --deepen-for-analysis $CLONE_OPTIONS
    echo "Step 1 complete."
fi

# --- Step 2: Run Analysis ---
if [ "$NO_ANALYSIS" = false ]; then
    echo "-------------------------------------------"
    echo "Step 2: Running daily activity analysis..."
    ANALYSIS_SCRIPT="productivity/run_daily_activity_analysis.py"

    python3 "$ANALYSIS_SCRIPT" \
        "$REPOS_DIR" \
        "$OUTPUT_DIR" \
        --ai-patterns "$AI_PATTERNS" \
        --bot-patterns "$BOT_PATTERNS" \
        --start-date "$START_DATE" \
        --end-date "$END_DATE" \
        --comparison-date "$COMPARISON_DATE" \
        --max-workers "$MAX_WORKERS" \
        --main-branch-only

    echo "-------------------------------------------"
    echo "✅ Daily Activity Analysis Pipeline finished successfully."
    echo "Results are in '$OUTPUT_DIR'."
else
    echo "-------------------------------------------"
    echo "✅ Cloning step finished. Skipping analysis as requested."
fi
