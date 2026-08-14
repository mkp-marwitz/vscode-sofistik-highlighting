"""Package this VS Code extension folder into a .vsix without needing Node/npm.

Mirrors vsce's default behavior: include everything under the extension
root except what .vscodeignore excludes, wrap it under an "extension/"
prefix, and add the two VSIX-specific manifest files at the archive root.

Usage: python tools/build-vsix.py
"""
import fnmatch
import json
import os
import zipfile
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_ignore_patterns():
    path = os.path.join(ROOT, '.vscodeignore')
    patterns = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    patterns.append(line)
    return patterns


def is_ignored(relpath, patterns):
    posix = relpath.replace(os.sep, '/')
    for pat in patterns:
        pat = pat.rstrip('/')
        if fnmatch.fnmatch(posix, pat) or fnmatch.fnmatch(posix, pat + '/*'):
            return True
    return False


def collect_files():
    patterns = load_ignore_patterns()
    always_skip = {'.vscodeignore', '.gitignore', '.npmignore'}
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        relDir = os.path.relpath(dirpath, ROOT)
        relDir = '' if relDir == '.' else relDir
        dirnames[:] = [d for d in dirnames if not is_ignored(os.path.join(relDir, d), patterns)]
        for name in filenames:
            if name in always_skip or name.endswith('.vsix'):
                continue
            rel = os.path.join(relDir, name) if relDir else name
            if is_ignored(rel, patterns):
                continue
            files.append(rel)
    return sorted(files)


def content_type_for(ext):
    return {
        'json': 'application/json',
        'md': 'text/markdown',
        'js': 'application/javascript',
        'cson': 'text/plain',
        'code-snippets': 'application/json',
        'dat': 'text/plain',
        'txt': 'text/plain',
        'png': 'image/png',
    }.get(ext, 'application/octet-stream')


def build_content_types(files):
    exts = set()
    for f in files:
        name = os.path.basename(f)
        ext = name.split('.', 1)[1] if '.' in name else ''
        if ext:
            exts.add(ext)
    exts.add('vsixmanifest')
    parts = ['<?xml version="1.0" encoding="utf-8"?>',
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">']
    for ext in sorted(exts):
        ct = 'text/xml' if ext == 'vsixmanifest' else content_type_for(ext)
        parts.append(f'<Default Extension="{ext}" ContentType="{ct}"/>')
    parts.append('</Types>')
    return '\n'.join(parts)


def build_manifest(pkg):
    name = pkg['name']
    version = pkg['version']
    publisher = pkg.get('publisher', 'local')
    display_name = escape(pkg.get('displayName', name))
    description = escape(pkg.get('description', ''))
    categories = ','.join(pkg.get('categories', []))
    engine = pkg.get('engines', {}).get('vscode', '*')
    return f'''<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
\t<Metadata>
\t\t<Identity Language="en-US" Id="{name}" Version="{version}" Publisher="{publisher}"/>
\t\t<DisplayName>{display_name}</DisplayName>
\t\t<Description xml:space="preserve">{description}</Description>
\t\t<Categories>{categories}</Categories>
\t\t<GalleryFlags>Public</GalleryFlags>
\t\t<Properties>
\t\t\t<Property Id="Microsoft.VisualStudio.Code.Engine" Value="{engine}"/>
\t\t\t<Property Id="Microsoft.VisualStudio.Code.ExtensionDependencies" Value=""/>
\t\t\t<Property Id="Microsoft.VisualStudio.Code.ExtensionPack" Value=""/>
\t\t\t<Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="workspace"/>
\t\t\t<Property Id="Microsoft.VisualStudio.Code.LocalizedLanguages" Value=""/>
\t\t</Properties>
\t</Metadata>
\t<Installation>
\t\t<InstallationTarget Id="Microsoft.VisualStudio.Code"/>
\t</Installation>
\t<Dependencies/>
\t<Assets>
\t\t<Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>
\t\t<Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true"/>
\t</Assets>
</PackageManifest>
'''


def main():
    with open(os.path.join(ROOT, 'package.json'), encoding='utf-8') as f:
        pkg = json.load(f)

    files = collect_files()
    out_name = f"{pkg['name']}-{pkg['version']}.vsix"
    out_path = os.path.join(ROOT, out_name)

    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', build_content_types(files))
        z.writestr('extension.vsixmanifest', build_manifest(pkg))
        for rel in files:
            arcname = 'extension/' + rel.replace(os.sep, '/')
            z.write(os.path.join(ROOT, rel), arcname)

    print(f'Wrote {out_path} ({len(files)} files packaged)')


if __name__ == '__main__':
    main()
