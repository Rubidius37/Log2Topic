"""Initialize a selected workspace using argument values, never generated code."""

import argparse
import os
import sys

# Embedded Python may omit the executed script's directory from sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from workspace_paths import ensure_workspace_initialized, resolve_workspace_state_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-path", required=True)
    parser.add_argument("--rule-template", choices=("simple", "research", "software"))
    args = parser.parse_args(argv)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    ensure_workspace_initialized(
        args.workspace_path,
        template_name=args.rule_template,
        backup_root=os.path.join(
            resolve_workspace_state_dir(script_dir, args.workspace_path), "source_id_backups"
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
