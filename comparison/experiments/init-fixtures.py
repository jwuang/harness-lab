"""Restore standalone Git roots for the three checked-in synthetic fixtures."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent


def git(directory, *args):
    return subprocess.run(
        ['git', '-C', str(directory), *args], check=True,
        text=True, capture_output=True,
    )


def main():
    for name in ('codex', 'claude', 'reference'):
        directory = ROOT / name
        if (directory / '.git').exists():
            print(f'{name}: existing Git metadata preserved')
            continue
        if not (directory / 'src/chunking.py').is_file():
            raise SystemExit(f'Missing synthetic fixture: {directory}')
        git(directory, 'init', '-b', 'main')
        git(directory, 'add', '--all')
        git(directory, '-c', 'user.name=Harness Lab Fixture',
            '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgsign=false', 'commit', '-m',
            f'Initialize synthetic {name} fixture')
        print(f'{name}: initialized standalone synthetic repository')


if __name__ == '__main__':
    main()
