from collections import defaultdict
import csv
import os
import tqdm
from commits_by_agents import (
    authors_filter,
    get_commits_by_filters,
    message_prefix_filter,
)

agents_no_hope = ["devin", "codex", "goose", "gemini", "trae"]
agents = [
    "Claude",
    "cursoragent",
    "Copilot",
    "aider-chat-bot",
    ("google-labs-jules[bot]", "jules"),
    ("jetbrains-junie[bot]", "junie"),
    ("openhands-agent", "openhands"),
    ("roomote-agent", "roo"),
    ("roomote[bot]", "roo"),
    ("roomote", "roo"),
    ("Cline Evaluation", "cline"),
] + agents_no_hope

pandex_filter = message_prefix_filter("🤖 Plandex → ", "pandex")


if __name__ == "__main__":
    for agent in agents:
        if isinstance(agent, tuple):
            agent, tag = agent
        else:
            tag = agent
        if not os.path.exists(f"./results_{tag}"):
            os.mkdir(f"./results_{tag}")

    with open("./tool_usage_summary_urls.csv") as fd:
        rows = [row for row in csv.reader(fd)]
        rows.pop(0)

        for row in tqdm.tqdm(rows):
            if len(row) < 2:
                continue
            name = row[0]
            url = row[1] + ".git"
            co_authors_to_check = [
                agent
                for agent in agents
                if (
                    isinstance(agent, str)
                    and not os.path.exists(f"./results_{agent}/{name}.list")
                )
                or (
                    isinstance(agent, tuple)
                    and not os.path.exists(f"./results_{agent[1]}/{name}.list")
                )
            ]

            if len(co_authors_to_check) == 0:
                continue
            filters = [authors_filter(co_authors_to_check), pandex_filter]
            try:
                data = defaultdict(list)
                for author, commit in get_commits_by_filters(
                    url, filters
                ):
                    data[author].append(commit)
            except Exception as e:
                if isinstance(e, KeyboardInterrupt):
                    raise e
                print("failed:", name)
            for agent, commits in data.items():
                with open(f"./results_{agent}/{name}.list", "w") as fd:
                    fd.write("\n".join(map(lambda c: c.hash, commits)))
