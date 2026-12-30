import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time


def sm(*args):
    run = subprocess.run(['skills-manager-cli', '--json', *args],
                         text=True, stdout=subprocess.PIPE, check=True)
    return json.loads(run.stdout)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_name(name):
    check(len(name) <= 64 and re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*', name),
          f'Invalid managed name: {name}')


def check_directory(path):
    if os.path.lexists(path):
        info = path.lstat()
        check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid(),
              f'Expected user-owned directory: {path}')


def check_metadata(directory):
    check_directory(directory)
    if directory.exists():
        for path in directory.iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                check_metadata(path)
            else:
                check(stat.S_ISREG(mode), f'Unsafe manager metadata: {path}')


def check_library(manager, library):
    # Even `repo status` initializes the configured store, migrates legacy
    # entries and can reindex or prune metadata. Check before starting it.
    check_file(manager / '.skills-manager.lock')  # The CLI truncates this file when locking.
    home = manager.parent
    config = Path(os.environ.get('XDG_CONFIG_HOME', ''))
    if sys.platform == 'darwin':
        config = home / 'Library/Application Support'
    elif not config.is_absolute():
        config = home / '.config'
    path = config / 'skills-manager/repo-config.json'
    if path.exists():
        repo = json.loads(path.read_text())
        check(repo.get('repo_path') in (None, str(manager)) and not repo.get('pending_migration_from')
              and not repo.get('repoint_from'), f'Unexpected manager location or migration: {path}')
    check_directory(library)
    legacy = home / '.agent-skills'
    check(library.exists() or not os.path.lexists(legacy), f'Refusing legacy migration: {legacy}')
    check_metadata(library / '.skills-manager')


def tree(root):
    check(root.is_absolute() and not root.is_symlink() and root.is_dir(),
          f'Invalid skill directory: {root}')
    files = {}

    def visit(directory):
        for path in directory.iterdir():
            mode = path.lstat().st_mode
            check(path.name not in ('.git', '.DS_Store') and not stat.S_ISLNK(mode),
                  f'Unsupported skill entry: {path}')
            if stat.S_ISDIR(mode):
                visit(path)
            else:
                check(stat.S_ISREG(mode), f'Unsupported skill file: {path}')
                with path.open('rb') as f:
                    files[path.relative_to(root)] = (mode & 0o111, hashlib.file_digest(f, 'sha256').digest())

    visit(root)
    check(Path('SKILL.md') in files, f'Missing {root}/SKILL.md')
    return files


def atomic_write(path, data):
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with f:
            f.write(data)
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def save(path, state):
    atomic_write(path, json.dumps(state, sort_keys=True).encode())


def registered(key, target):
    found = False
    for agent in sm('agents', 'list'):
        path = Path(agent['skills_dir'])
        if agent['key'] == key:
            check(not found and agent['is_custom'] and agent['enabled']
                  and path == target and not agent['read_by'],
                  f'Conflicting agent {key}: {agent}, expected {target}')
            found = True
        else:
            check(path.resolve() != target.resolve() and key not in agent['read_by'],
                  f'Agent {agent["key"]} aliases {target}')
    return found


def skills(names, key):
    rows = {}
    for row in sm('skills', 'list'):
        name = row['name']
        if name in names or key in row['deployed_to']:
            check(name not in rows, f'Duplicate installed skill: {name}')
            rows[name] = row
    return rows


def verify(row, library, record, origin, expected):
    name = row['name']
    path = library / name
    details = f'{name} at {path}, expected {origin}, deployed_to={row["deployed_to"]}'
    check(record, f'{details}: missing provenance; verify the existing install explicitly')
    check(row['path'] == str(path) and row['source_type'] == 'local'
          and row['source_ref'] == record['source_ref'] and origin == record['origin']
          and row['id'] == record.get('id', row['id']), f'{details}: conflicting source or ID')
    try:
        check(tree(path) == expected, 'modified skill contents')
    except (OSError, RuntimeError) as error:
        raise RuntimeError(f'{details}: {error}') from error
    record['id'] = row['id']


def check_unmanaged(path, *, root=True, agents=False):
    # Both roots discover SKILL.md. Other Markdown is root-only in Pi's
    # profile directory, but nested-only in ~/.agents/skills.
    check(not path.is_symlink(), f'Unmanaged skill path: {path}')
    if root and not agents and path.name in ('.gitignore', '.ignore', '.fdignore'):
        raise RuntimeError(f'Unmanaged skill discovery rules: {path}')
    if path.name.startswith('.') or path.name == 'node_modules':
        return
    if path.is_dir():
        for child in path.iterdir():
            check_unmanaged(child, root=False, agents=agents)
    else:
        markdown = not root if agents else root
        check(path.name != 'SKILL.md' and not (markdown and path.name.endswith('.md')),
              f'Unmanaged skill path: {path}')


def deployments(key, target, library, rows, owned, wanted):
    current = {}
    for name in rows.keys() | owned.keys() | wanted.keys():
        check_name(name)
        link = target / name
        row = rows.get(name)
        if row and key in row['deployed_to']:
            check(owned.get(name) == row['id'] and row['path'] == str(library / name)
                  and not (library / name).is_symlink() and (library / name).is_dir()
                  and link.is_symlink() and link.readlink() == library / name,
                  f'Unmanaged or incorrect deployment: {link}')
            current[name] = row['id']
        else:
            check(not os.path.lexists(link), f'Unmanaged skill path: {link}')
    return current


def change(action, ids, key, dry_run=False):
    if ids:
        flags = ['--dry-run'] if dry_run else []
        report = sm('skills', action, *ids, '--agent', key, *flags)
        check(report['ok'] and not report.get('preserved') and report['agents'] == [key],
              f'Incomplete {action} for {key}: {report}')


def provision(manifest, manager, key, target):
    library = manager / 'skills'
    state_path = manager / 'pi-profiles.json'
    for path in (state_path, manager / 'skills-manager.db', manager / '.secret.key'):
        check(not path.is_symlink(), f'Unexpected symlink: {path}')
    check_library(manager, library)
    state = json.loads(state_path.read_text()) if state_path.exists() else {
        'installs': {}, 'managed': {}, 'pending': {}}
    installs = state['installs']
    sources, origins = manifest['sources'], manifest['origins']
    check(sources.keys() == origins.keys(), 'Mismatched sources and origins')
    expected = {}
    for name, source in sources.items():
        check_name(name)
        if not os.path.lexists(library / name):
            # Reindex drops missing rows, but recreating the path would revive
            # dangling deployments in other profiles with the new contents.
            consumers = {agent for group in ('managed', 'pending')
                         for agent, ids in state[group].items() if name in ids}
            check(not consumers, f'Missing {name}, expected {origins[name]}, deployed_to={sorted(consumers)}')
        path = Path(source)
        check(path.resolve() == path and '.git' not in path.parts, f'Unsafe source: {source}')
        expected[name] = tree(path)

    managed = state['managed'].get(key, {})
    pending = state['pending'].get(key, {})
    # An interrupted addition is recoverable only while still selected.
    owned = managed | {n: i for n, i in pending.items() if n in sources}
    if key and target.exists():
        for path in target.iterdir():
            if path.name not in owned:
                check_unmanaged(path)

    check(sm('repo', 'status')['skills_dir'] == str(library), f'Expected library at {library}')
    names = managed.keys() | sources.keys()
    rows = skills(names, key)
    if key:
        exists = registered(key, target)
        current = deployments(key, target, library, rows, owned, sources)

    missing = sources.keys() - rows.keys()
    recovered = False
    for name in sources:
        if name in missing:
            check(not os.path.lexists(library / name), f'Untracked skill: {library / name}')
        else:
            record = installs.get(name)
            if record and 'id' not in record:
                recovered = True
            verify(rows[name], library, record, origins[name], expected[name])
    if key:
        target.parent.mkdir(mode=0o700, exist_ok=True)
        target.mkdir(mode=0o700, exist_ok=True)
        if not exists:
            sm('agents', 'add-custom', key, '--path', str(target))
            check(registered(key, target), f'Cannot register {key}: {target}')
    if missing:
        # Journal intent before the CLI can commit an install. Retry requires
        # the same local source_ref, approved origin and whole-tree contents.
        for name in sorted(missing):
            installs[name] = {'origin': origins[name], 'source_ref': sources[name]}
            save(state_path, state)
            result = sm('skills', 'install', '--local', sources[name], '--name', name)
            installs[name]['id'] = result['skill_id']
        rows = skills(names, key)
        for name in missing:
            check(name in rows, f'Install missing: {name}')
            verify(rows[name], library, installs[name], origins[name], expected[name])
    if missing or recovered:
        save(state_path, state)
    if not key:
        return

    desired = {name: rows[name]['id'] for name in sources}
    add = {n: desired[n] for n in desired.keys() - current.keys()}
    remove = []
    for name in current.keys() - desired.keys():
        check(installs.get(name, {}).get('id') == current[name], f'Unknown install: {name}')
        remove.append(current[name])
    change('deploy', add.values(), key, dry_run=True)
    change('undeploy', remove, key, dry_run=True)
    if add:
        state['pending'][key] = pending | add
        save(state_path, state)
        change('deploy', add.values(), key)
        rows = skills(names, key)
        check(deployments(key, target, library, rows, current | add, sources) == current | add,
              f'Incomplete deployment: {target}')
    if remove:
        change('undeploy', remove, key)
        rows = skills(names, key)
        check(deployments(key, target, library, rows, desired, sources) == desired,
              f'Incomplete undeployment: {target}')
    if managed != desired or pending or add:
        state['managed'][key] = desired
        state['pending'].pop(key, None)
        save(state_path, state)


def check_file(path):
    if os.path.lexists(path):
        info = path.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1,
              f'Unsafe profile file: {path}')


def load_object(path):
    check_file(path)
    if not path.exists():
        return {}

    def unique(pairs):
        check(len(dict(pairs)) == len(pairs), f'Duplicate JSON key in {path}')
        return dict(pairs)

    def finite(number):
        value = float(number)
        check(math.isfinite(value), f'Non-finite JSON number in {path}')
        return value

    try:
        value = json.loads(path.read_text(), object_pairs_hook=unique, parse_float=finite, parse_constant=finite)
    except ValueError as error:
        raise RuntimeError(f'Invalid JSON in {path}') from error
    check(isinstance(value, dict), f'Expected JSON object in {path}')
    return value


def same_json(left, right):
    # Python considers True == 1, but Pi distinguishes booleans from numbers.
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def merge_settings(path, old, desired):
    current = load_object(path)
    merged = current.copy()
    for key in (old.keys() | desired.keys()) - {'packages', 'extensions'}:
        check(key in ('defaultThinkingLevel', 'defaultProjectTrust', 'enableSkillCommands', 'theme'),
              f'Unexpected managed setting {path}: {key}')
        if key in current:
            check(any(key in group and same_json(current[key], group[key]) for group in (old, desired)),
                  f'Conflicting setting {path}: {key}')
            del merged[key]
    merged.update(desired)
    if 'extensions' in old or 'extensions' in desired:
        extensions = current.get('extensions', [])
        check(isinstance(extensions, list) and all(isinstance(item, str) for item in extensions),
              f'Expected extensions array in {path}')
        check(not {'+builtin:mcp', 'builtin:mcp'}.intersection(extensions),
              f'Conflicting builtin:mcp override in {path}')
        merged['extensions'] = [item for item in extensions if item != '-builtin:mcp'] + desired.get('extensions', [])
    previous, pins = old.get('packages', []), desired.get('packages', [])
    packages = current.get('packages', [])
    check(isinstance(previous, list) and all(isinstance(pin, str) and pin.startswith('npm:') for pin in previous),
          f'Invalid managed packages for {path}')
    check(isinstance(packages, list), f'Expected packages array in {path}')
    managed = {pin.rsplit('@', 1)[0] for pin in previous + pins}
    unrelated = []
    for entry in packages:
        source = entry.get('source') if isinstance(entry, dict) else entry
        check(isinstance(source, str), f'Invalid package in {path}')
        if source.startswith('npm:'):
            # Pi trims the spec after npm: and keeps the first entry for a name.
            source = 'npm:' + re.sub(r'^[\s\ufeff]+|[\s\ufeff]+$', '', source[4:])
        if source.split('@', 1)[0] in managed:
            check(isinstance(entry, str) and source in previous + pins, f'Conflicting package in {path}: {source}')
        else:
            unrelated.append(entry)
    if previous or pins:
        merged['packages'] = unrelated + pins
    return current, merged


def render(root, manifest, *, write):
    state = root / '.managed.json'
    old = load_object(state)
    files = {name: Path(path).read_bytes() for name, path in manifest['files'].items()}
    if 'AGENTS.md' in files:
        parts = ['AGENTS.md', *(k for k in sorted(files) if re.fullmatch(r'rules/[^/]+\.md', k))]
        files['AGENTS.md'] = ('\n\n'.join(files[k].decode().rstrip() for k in parts) + '\n').encode()
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    previous = old.get('files', {})
    check(isinstance(previous, dict) and isinstance(old.get('settings', {}), dict),
          f'Invalid profile ownership: {state}')
    changes = {}
    for name in sorted(previous.keys() | files.keys()):
        check(re.fullmatch(r'AGENTS\.md|mcp\.json|(?:extensions|prompts|rules)/(?:[\w-]+/)*[\w-]+\.[\w-]+', name),
              f'Invalid managed path: {name}')
        path = root / name
        for parent in reversed(path.relative_to(root).parents):
            check_directory(root / parent)
        check_file(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if digest != digests.get(name):
            check(digest is None or digest == previous.get(name), f'Conflicting profile file: {path}')
            changes[path] = files.get(name)

    settings = root / 'settings.json'
    lock = root / 'settings.json.lock'
    desired = manifest['settings']
    current, merged = merge_settings(settings, old.get('settings', {}), desired)
    if os.path.lexists(lock):
        # Pi's proper-lockfile considers a lock stale after 10s without an mtime refresh.
        info = lock.lstat()
        check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
              and info.st_mtime < time.time() - 10 and not any(lock.iterdir()),
              f'Busy or unsafe settings lock: {lock}')
        if write:
            latest = lock.lstat()
            check(os.path.samestat(info, latest) and info.st_mtime_ns == latest.st_mtime_ns,
                  f'Settings lock changed: {lock}')
            lock.rmdir()
    if not write:
        return
    for path, data in changes.items():
        if data is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(path, data)
            check(path.read_bytes() == data, f'Failed to write {path}')
    if not same_json(merged, current):
        # Cooperate with Pi's proper-lockfile when a running session saves settings.
        lock.mkdir()
        try:
            check(same_json(load_object(settings), current), f'Settings changed while provisioning: {settings}')
            save(settings, merged)
            check(same_json(load_object(settings), merged), f'Failed to write {settings}')
        finally:
            lock.rmdir()
    ownership = {'files': digests, 'settings': desired, 'skills': sorted(manifest['sources'])}
    if not same_json(old, ownership):
        save(state, ownership)


def reconcile(manifest: dict) -> None:
    home = Path(os.environ['HOME'])
    check(home.is_absolute() and '..' not in home.parts, f'Invalid HOME: {home}')
    check_directory(home)
    manager = home / '.skills-manager'
    check_directory(manager)
    manager.mkdir(mode=0o700, exist_ok=True)
    lock = manager / 'pi-profiles.lock'
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+'):
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1,
              f'Unsafe lock: {lock}')
        fcntl.flock(fd, fcntl.LOCK_EX)
        profile = manifest['profile']
        key = target = None
        if profile is not None:
            check_name(profile)
            # Pi also scans this user root even in untrusted projects.
            global_skills = home / '.agents/skills'
            check_directory(global_skills)
            if global_skills.exists():
                for path in global_skills.iterdir():
                    check_unmanaged(path, agents=True)
            key = f'pi-{profile}'
            root = home / f'.agents-{profile}'
            target = root / 'skills'
            check_directory(root)
            check_directory(target)
            check(not os.path.lexists(root / '.git'), f'Refusing checkout: {root}/.git')
            for name in ('sessions', 'npm', 'pi-hermes-memory', 'projects-memory'):
                check_directory(root / name)
            check_file(root / 'auth.json')
            render(root, manifest, write=False)
        provision(manifest, manager, key, target)
        if key:
            render(root, manifest, write=True)


if __name__ == '__main__':
    reconcile(json.loads(Path(sys.argv[1]).read_text()))
