#!/usr/bin/env python3
"""Read-only inventory and image integrity check for recovered files."""
import argparse
import csv
import hashlib
import os
import stat
import sys
import time
import warnings
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image, ImageFile, UnidentifiedImageError
except ImportError:
    print('Pillow fehlt. Installation: python -m pip install Pillow')
    sys.exit(2)

ImageFile.LOAD_TRUNCATED_IMAGES = False
Image.init()
IMAGE_EXT = set(Image.registered_extensions()) | {'.heic', '.heif', '.avif', '.dng', '.arw', '.cr2', '.cr3', '.nef', '.raf', '.orf', '.rw2', '.pef', '.srw', '.jxl'}
EXTRA_FORMATS = {'.heic', '.heif', '.avif', '.dng', '.arw', '.cr2', '.cr3', '.nef', '.raf', '.orf', '.rw2', '.pef', '.srw', '.jxl', '.svg', '.ico', '.psd', '.eps', '.pdf'}
RASTER = {'JPEG', 'PNG', 'GIF', 'BMP', 'TIFF', 'WEBP', 'ICO', 'MPO', 'JPEG2000', 'AVIF', 'HEIF', 'TGA', 'PCX', 'PPM', 'DDS', 'QOI'}
CHUNK = 4 * 1024 * 1024
FIELDS = ['Pfad','Bytes','Endung','Status','Bildformat','Breite','Hoehe','Frames','EXIF_Aufnahmedatum','EXIF_Quelle','SHA256','Hinweis']

def print(*args, **kwargs):
    if sys.stdout is not None:
        import builtins
        builtins.print(*args, **kwargs)

def sha256(path, stop=None):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(CHUNK), b''):
            if stop and stop.is_set():
                raise KeyboardInterrupt
            h.update(chunk)
    return h.hexdigest()

def exif_date(im):
    try:
        exif = im.getexif()
        sub = exif.get_ifd(34665) if 34665 in exif else {}
        for tag, name in [(36867, 'DateTimeOriginal'), (36868, 'DateTimeDigitized'), (306, 'DateTime')]:
            v = sub.get(tag) or exif.get(tag)
            if v:
                if isinstance(v, bytes):
                    v = v.decode('ascii', 'replace')
                v = str(v).strip('\x00 ')
                try:
                    date = datetime.strptime(v, '%Y:%m:%d %H:%M:%S').isoformat(sep=' ')
                    return date, name, ''
                except ValueError:
                    return '', '', 'EXIF-Datum ungueltig: ' + v
        return '', '', ''
    except Exception as e:
        return '', '', 'EXIF nicht lesbar: ' + str(e)

def inspect_image(path, row):
    ext = path.suffix.lower()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(path) as im:
                fmt = im.format or ''
                row['Bildformat'] = fmt
                row['Breite'], row['Hoehe'] = im.size
                if ext in EXTRA_FORMATS and ext not in Image.registered_extensions():
                    return 'FORMAT_NICHT_VOLL_GEPRUEFT', 'Moeglicherweise nur eingebettetes Vorschaubild; Format nicht nativ unterstuetzt.'
                if fmt not in RASTER or ext in {'.dng','.arw','.cr2','.cr3','.nef','.raf','.orf','.rw2','.pef','.srw','.psd','.eps','.pdf'}:
                    return 'FORMAT_NICHT_VOLL_GEPRUEFT', 'Spezialformat; eine Vorschau beweist nicht die Integritaet des Originals.'
                row['Frames'] = getattr(im, 'n_frames', 1)
                row['EXIF_Aufnahmedatum'], row['EXIF_Quelle'], note = exif_date(im)
            # verify on a fresh instance, then decode every frame separately.
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                for i in range(row['Frames']):
                    im.seek(i)
                    im.load()
            return 'BILD_LESBAR', note
    except (Image.DecompressionBombWarning, Image.DecompressionBombError, MemoryError) as e:
        return 'BILD_NICHT_GEPRUEFT', 'Sicherheits-/Speicherlimit: ' + str(e)
    except UnidentifiedImageError as e:
        if ext in EXTRA_FORMATS or ext not in Image.registered_extensions():
            return 'FORMAT_NICHT_VOLL_GEPRUEFT', str(e)
        return 'BILD_FEHLER', str(e)
    except Exception as e:
        return 'BILD_FEHLER', f'{type(e).__name__}: {e}'

def reparse(path):
    s = path.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, 'st_file_attributes', 0) & 0x400)

def inventory(root, issues):
    paths = []
    def onerror(e):
        issues.append(str(e))
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        base = Path(folder)
        for name in dirs[:]:
            try:
                if reparse(base / name):
                    dirs.remove(name); issues.append(f'Verknuepfung ausgelassen: {base / name}')
            except OSError as e:
                dirs.remove(name); issues.append(str(e))
        for name in names:
            p = base / name
            try:
                if reparse(p) or not p.is_file():
                    issues.append(f'Keine regulaere Datei: {p}'); continue
                paths.append(p)
            except OSError as e:
                issues.append(str(e))
    return sorted(paths)

def safe_csv(value):
    # Prevent formula execution when opening untrusted recovered names in Excel.
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
        return "'" + value
    return value

def write_row(writer, row):
    writer.writerow({k: safe_csv(v) for k,v in row.items()})

def main():
    parser = argparse.ArgumentParser(description='NEXUS RESCUE CHECK - nur lesende Dateipruefung')
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', default=str(Path.home() / 'NEXUS_Check_Reports'))
    args = parser.parse_args()
    return scan(args.source, args.output)[0]

def scan(source, output, progress=None, stop=None):
    source = Path(source).resolve()
    out = Path(output).resolve()
    def notify(**data):
        if progress: progress(data)
    if not source.is_dir():
        raise ValueError(f'Quellordner nicht gefunden: {source}')
    if out == source or source in out.parents:
        raise ValueError('Berichtsordner muss ausserhalb des Quellordners liegen.')
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    report = out / stamp
    report.mkdir(exist_ok=False)
    print(f'Quelle: {source}\nBerichte: {report}\nDateien werden NICHT veraendert oder geloescht.\n')
    notify(phase='inventory', report=str(report))
    issues = []
    paths = inventory(source, issues)
    notify(phase='scan', done=0, total=len(paths), counts={}, current='', report=str(report))
    counts = Counter()
    groups = defaultdict(list)
    total_bytes = 0
    start = time.monotonic()
    last = 0
    interrupted = False
    try:
        with (report / 'dateien.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=';')
            writer.writeheader()
            for i, p in enumerate(paths, 1):
                if stop and stop.is_set(): raise KeyboardInterrupt
                row = dict.fromkeys(FIELDS, '')
                row['Pfad'] = str(p.relative_to(source))
                row['Endung'] = p.suffix.lower()
                try:
                    row['Bytes'] = p.stat().st_size
                    total_bytes += row['Bytes']
                    row['SHA256'] = sha256(p, stop)
                    if row['Bytes'] == 0:
                        row['Status'] = 'LEER'
                    elif row['Endung'] in IMAGE_EXT and row['Endung'] != '.pdf':
                        row['Status'], row['Hinweis'] = inspect_image(p, row)
                    else:
                        row['Status'] = 'NUR_HASH_GEPRUEFT'
                    if row['Bytes'] > 0:
                        groups[(row['Bytes'], row['SHA256'])].append((row['Pfad'], row['Status']))
                except Exception as e:
                    row['Status'] = 'LESEFEHLER'
                    row['Hinweis'] = f'{type(e).__name__}: {e}'
                counts[row['Status']] += 1
                write_row(writer, row)
                if i == len(paths) or time.monotonic() - last >= 2:
                    print(f'[{i}/{len(paths)}] {i/max(1,len(paths))*100:.1f}% | Bilder lesbar: {counts["BILD_LESBAR"]} | Bildfehler: {counts["BILD_FEHLER"]}', flush=True)
                    notify(phase='scan', done=i, total=len(paths), counts=dict(counts), current=str(p.relative_to(source)), report=str(report))
                    f.flush()
                    last = time.monotonic()
    except KeyboardInterrupt:
        interrupted = True
        print('\nAbgebrochen - Teilbericht wird gespeichert.')
    notify(phase='finalize', done=sum(counts.values()), total=len(paths), counts=dict(counts), report=str(report))
    duplicate_groups = 0
    duplicate_copies = 0
    duplicate_bytes = 0
    with (report / 'duplikate.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['Gruppe','SHA256','Bytes','Pfad','Status'], delimiter=';')
        w.writeheader()
        for (size, digest), members in groups.items():
            if len(members) < 2: continue
            duplicate_groups += 1
            duplicate_copies += len(members) - 1
            duplicate_bytes += size * (len(members) - 1)
            for path, status in members:
                write_row(w, {'Gruppe':duplicate_groups,'SHA256':digest,'Bytes':size,'Pfad':path,'Status':status})
    with (report / 'auffaelligkeiten.csv').open('w', encoding='utf-8-sig', newline='') as dst, (report / 'dateien.csv').open(encoding='utf-8-sig', newline='') as src:
        w = csv.DictWriter(dst, fieldnames=FIELDS, delimiter=';'); w.writeheader()
        for row in csv.DictReader(src, delimiter=';'):
            if row['Status'] not in {'BILD_LESBAR','NUR_HASH_GEPRUEFT'} or row['Hinweis']:
                w.writerow(row)
    (report / 'inventar_hinweise.txt').write_text('\n'.join(issues) or 'Keine Inventarhinweise.', encoding='utf-8-sig')
    lines = [
        'NEXUS RESCUE CHECK - Zusammenfassung',
        f'Quelle: {source}', f'Status: {"ABGEBROCHEN / Teilbericht" if interrupted else "FERTIG"}',
        f'Dateien gefunden: {len(paths)}', f'Dateien geprueft: {sum(counts.values())}',
        f'Datenmenge verarbeitet (GiB): {total_bytes / 2**30:.2f}',
        f'Bild lesbar: {counts["BILD_LESBAR"]}', f'Bildfehler: {counts["BILD_FEHLER"]}',
        f'Bilder nicht geprueft (Limit): {counts["BILD_NICHT_GEPRUEFT"]}',
        f'Formate nicht voll geprueft: {counts["FORMAT_NICHT_VOLL_GEPRUEFT"]}',
        f'Andere Dateien (nur SHA256, keine Inhaltsvalidierung): {counts["NUR_HASH_GEPRUEFT"]}',
        f'Leere Dateien: {counts["LEER"]}', f'Lesefehler: {counts["LESEFEHLER"]}',
        f'Duplikatgruppen (bytegleich per SHA256): {duplicate_groups}',
        f'Zusaetzliche Kopien (ohne je ein Exemplar): {duplicate_copies}',
        f'Theoretisch redundante Daten (GiB): {duplicate_bytes / 2**30:.2f}',
        f'Inventarhinweise: {len(issues)}', f'Laufzeit (Minuten): {(time.monotonic()-start)/60:.1f}',
        '', 'Keine Quelldateien wurden veraendert, verschoben oder geloescht.',
        'BILD_LESBAR bedeutet, dass Pillow die Datei verifizieren und dekodieren konnte.',
        'Es garantiert keine visuell fehlerfreien Bilder oder Uebereinstimmung mit dem Original.',
        'Andere Dateien, insbesondere Videos und Dokumente, wurden nicht inhaltlich validiert.',
        'EXIF-Daten koennen fehlen oder falsch sein. Duplikate wurden nicht geloescht.',
    ]
    (report / 'zusammenfassung.txt').write_text('\n'.join(lines)+'\n', encoding='utf-8-sig')
    print('\n'+'\n'.join(lines)+'\n\nBerichte: '+str(report))
    notify(phase='done', done=sum(counts.values()), total=len(paths), counts=dict(counts), report=str(report), summary='\n'.join(lines), duplicates=duplicate_copies)
    return (130 if interrupted else 0), report

if __name__ == '__main__':
    sys.exit(main())
