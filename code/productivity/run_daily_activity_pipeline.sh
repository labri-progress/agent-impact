#!/bin/bash
#
# Orchestrates the daily developer activity analysis pipeline.
#
# This script selects projects from a manifest, clones/updates them, runs an
# analysis, and optionally generates visualizations.
#
# Usage:
#   ./run_daily_activity_pipeline.sh [options] <input_manifest.csv> <output_directory>
#
# Options:
#   -n, --sample-size <N>    Select N adopters and N non-adopters for the analysis.
#   --tools <names>          Comma-separated list of tool names to analyze.
#   --update-repos           Update existing repositories to their latest version.
#   --no-analysis            Only run the project selection and cloning steps.
#   --analysis-only          Only run the analysis step, skipping selection and cloning.
#   --no-visualizations      Run the full pipeline but skip the final visualization step.
#   --only-visualizations    Only run the final visualization step.
#   --vis-min-days <N>       Minimum active days for an author to be in visualizations (default: 5).
#   --help                   Show this help message.

set -e

# --- Default Configuration ---
AI_PATTERNS="config/ai_authors.csv"
BOT_PATTERNS="config/bots.csv"
START_DATE="2025-05-01"
END_DATE="2025-07-01"
MAX_WORKERS=10
SAMPLE_SIZE=""
TOOLS="Claude Code" # Default tool
UPDATE_REPOS=false
NO_ANALYSIS=false
ANALYSIS_ONLY=false
NO_VISUALIZATIONS=false
ONLY_VISUALIZATIONS=false
VIS_MIN_DAYS=5

# --- Helper Functions ---
show_help() {
    echo "Usage: $0 [options] <input_manifest.csv> <output_directory>"
    echo ""
    echo "Orchestrates the daily developer activity analysis pipeline."
    echo ""
    echo "Arguments:"
    echo "  input_manifest.csv  Path to the main manifest CSV file."
    echo "  output_directory    The base directory for all pipeline outputs."
    echo ""
    echo "Options:"
    echo "  -n, --sample-size <N>    Select N adopters and N non-adopters."
    echo "  --tools <names>          Comma-separated list of tool names to analyze."
    echo "  --update-repos           Update existing repositories to their latest version."
    echo "  --no-analysis            Only run the selection and cloning steps."
    echo "  --analysis-only          Only run the analysis step, skipping selection and cloning."
    echo "  --no-visualizations      Run the full pipeline but skip the final visualization step."
    echo "  --only-visualizations    Only run the final visualization step."
    echo "  --vis-min-days <N>       Minimum active days for an author to be in visualizations (default: 5)."
    echo "  --help                   Display this help message and exit."
}

run_visualizations() {
    echo "-------------------------------------------"
    echo "Step 4: Generating daily activity visualizations..."
    VISUALIZATION_SCRIPT="productivity/generate_daily_activity_visualizations.py"

    python3 "$VISUALIZATION_SCRIPT" "$OUTPUT_DIR" --min-days "$VIS_MIN_DAYS"
    echo "Step 4 complete. Visualizations are in '$OUTPUT_DIR/daily_activity'."
}


# --- Argument Parsing ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        -n|--sample-size)
            SAMPLE_SIZE="$2"
            shift 2
            ;;
        --tools)
            TOOLS="$2"
            shift 2
            ;;
        --update-repos)
            UPDATE_REPOS=true
            shift
            ;;
        --no-analysis)
            NO_ANALYSIS=true
            shift
            ;;
        --analysis-only)
            ANALYSIS_ONLY=true
            shift
            ;;
        --no-visualizations)
            NO_VISUALIZATIONS=true
            shift
            ;;
        --only-visualizations)
            ONLY_VISUALIZATIONS=true
            shift
            ;;
        --vis-min-days)
            VIS_MIN_DAYS="$2"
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
if [ "$ONLY_VISUALIZATIONS" = false ]; then
    if [ -z "$INPUT_MANIFEST" ] || [ -z "$OUTPUT_DIR" ]; then
        echo "Error: Missing required arguments."
        show_help
        exit 1
    fi
elif [ -z "$OUTPUT_DIR" ]; then
     echo "Error: Missing required argument <output_directory> for --only-visualizations."
     show_help
     exit 1
fi


# --- Pipeline Configuration ---
SELECTED_PROJECTS_DIR="$OUTPUT_DIR/selected_projects"
SELECTED_REPOS_CSV="$SELECTED_PROJECTS_DIR/selected_repos.csv"
CLONED_REPOS_CSV="$SELECTED_PROJECTS_DIR/cloned_repos.csv"

# --- Pipeline Execution ---

if [ "$ONLY_VISUALIZATIONS" = true ]; then
    echo "Starting Daily Activity Visualization Step Only..."
    run_visualizations
    echo "✅ Visualizations generated successfully."
    exit 0
fi

echo "Starting Daily Activity Analysis Pipeline..."
echo "Output directory:   $OUTPUT_DIR"
echo "-------------------------------------------"

if [ "$ANALYSIS_ONLY" = false ]; then
    # --- Step 1: Select Projects ---
    echo "Step 1: Selecting projects from manifest..."
    SELECT_SCRIPT="productivity/select_projects.py"

    # Convert comma-separated string to space-separated for the python script
    IFS=',' read -r -a tool_array <<< "$TOOLS"
    SELECT_OPTIONS="--tools ${tool_array[@]}"

    if [ -n "$SAMPLE_SIZE" ]; then
        SELECT_OPTIONS="$SELECT_OPTIONS --sample-size $SAMPLE_SIZE"
    fi

    python3 "$SELECT_SCRIPT" "$INPUT_MANIFEST" "$SELECTED_REPOS_CSV" $SELECT_OPTIONS
    echo "Step 1 complete. Selected projects list is at: $SELECTED_REPOS_CSV"

    # --- Step 2: Clone Repositories ---
    echo "-------------------------------------------"
    echo "Step 2: Cloning repositories and generating clean manifest..."
    CLONE_SCRIPT="productivity/clone_repos.py"
    CLONE_OPTIONS=""
    if [ "$UPDATE_REPOS" = true ]; then
        CLONE_OPTIONS="--update"
    fi

    # Calculate the shallow clone date (1 month before START_DATE)
    SHALLOW_CLONE_DATE=$(date -v-1m -jf "%Y-%m-%d" "$START_DATE" "+%Y-%m-%d" 2>/dev/null || date -d "$START_DATE -1 month" "+%Y-%m-%d")
    echo "Analysis start date: $START_DATE. Cloning with history since: $SHALLOW_CLONE_DATE"

    python3 "$CLONE_SCRIPT" "$SELECTED_REPOS_CSV" "$OUTPUT_DIR" \
        --output-manifest "$CLONED_REPOS_CSV" \
        --max-workers "$MAX_WORKERS" \
        --shallow-since "$SHALLOW_CLONE_DATE" \
        --deepen-for-analysis \
        $CLONE_OPTIONS
    echo "Step 2 complete. Clean manifest is at: $CLONED_REPOS_CSV"
fi


# --- Step 3: Run Analysis ---
if [ "$NO_ANALYSIS" = false ]; then
    echo "-------------------------------------------"
    echo "Step 3: Running daily activity analysis on successful clones..."
    ANALYSIS_SCRIPT="productivity/run_daily_activity_analysis.py"

    # The analysis script now uses the manifest of successfully cloned repos
    python3 "$ANALYSIS_SCRIPT" \
        "$CLONED_REPOS_CSV" \
        "$OUTPUT_DIR" \
        --ai-patterns "$AI_PATTERNS" \
        --bot-patterns "$BOT_PATTERNS" \
        --start-date "$START_DATE" \
        --end-date "$END_DATE" \
        --max-workers "$MAX_WORKERS" \
        --main-branch-only

    # --- Step 4: Generate Visualizations ---
    if [ "$NO_VISUALIZATIONS" = false ]; then
        run_visualizations
        echo "-------------------------------------------"
        echo "✅ Daily Activity Analysis Pipeline finished successfully."
        echo "Results are in '$OUTPUT_DIR'."
    else
        echo "-------------------------------------------"
        echo "✅ Daily Activity Analysis finished. Skipping visualizations as requested."
    fi
else
    echo "-------------------------------------------"
    echo "✅ Project selection and cloning finished. Skipping analysis as requested."
fi