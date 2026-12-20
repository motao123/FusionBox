#!/usr/bin/env python3
"""Generate a deterministic CycloneDX 1.4 SBOM for a FusionBox release tarball."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile


def _files_from_tarball(path, prefix):
    components = []
    with tarfile.open(path, 'r:*') as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            name = member.name
            if name.startswith('./'):
                name = name[2:]
            if prefix and name.startswith(prefix + '/'):
                name = name[len(prefix) + 1:]
            if not name or name.startswith('/') or '..' in name.split('/'):
                raise ValueError('unsafe tar member: ' + member.name)
            stream = archive.extractfile(member)
            if stream is None:
                continue
            digest = hashlib.sha256()
            size = 0
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                size += len(chunk)
            components.append({
                'type': 'file',
                'bom-ref': 'file:' + name,
                'name': name,
                'hashes': [{'alg': 'SHA-256', 'content': digest.hexdigest()}],
                'properties': [{'name': 'fusionbox:size', 'value': str(size)}],
            })
    components.sort(key=lambda item: item['name'])
    return components


def build_sbom(tarball, version, prefix='FusionBox'):
    path = Path(tarball)
    if not path.is_file():
        raise ValueError('tarball not found: ' + str(tarball))
    if not version or any(ch.isspace() for ch in version):
        raise ValueError('invalid version')
    components = _files_from_tarball(path, prefix)
    if not components:
        raise ValueError('tarball contains no files')
    return {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.4',
        'version': 1,
        'metadata': {
            'tools': [{'vendor': 'FusionBox', 'name': 'fusionbox-sbom', 'version': version}],
            'component': {
                'type': 'application',
                'bom-ref': 'fusionbox@' + version,
                'name': 'FusionBox',
                'version': version,
                'licenses': [{'license': {'id': 'MIT'}}],
            },
        },
        'components': components,
    }


def write_output(sbom, output):
    text = json.dumps(sbom, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    if output == '-':
        print(text, end='')
        return
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(target.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temp, 0o644)
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tarball', required=True, help='Release tarball (git archive) to inventory')
    parser.add_argument('--version', required=True, help='Release version/tag, e.g. v1.62.0')
    parser.add_argument('--output', required=True, help='Output CycloneDX JSON path, or - for stdout')
    parser.add_argument('--prefix', default='FusionBox', help='Top-level archive prefix to strip (default: FusionBox)')
    args = parser.parse_args(argv)
    try:
        sbom = build_sbom(args.tarball, args.version, args.prefix)
        write_output(sbom, args.output)
    except (OSError, ValueError, tarfile.TarError) as error:
        print('SBOM failed: ' + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
