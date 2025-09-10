#!/usr/bin/env python3

import argparse
import os.path
import time
import sys

class TarParser:
    _HEADER_FMT1 = '100s8s8s8s12s12s8sc100s255s'
    _HEADER_FMT2 = '6s2s32s32s8s8s155s12s'
    _HEADER_FMT3 = '6s2s32s32s8s8s12s12s112s31x'
    _READ_BLOCK = 16 * 2**20

    _FILE_TYPES = {
        b'0': 'Regular file',
        b'1': 'Hard link',
        b'2': 'Symbolic link',
        b'3': 'Character device node',
        b'4': 'Block device node',
        b'5': 'Directory',
        b'6': 'FIFO node',
        b'7': 'Reserved',
        b'D': 'Directory entry',
        b'K': 'Long linkname',
        b'L': 'Long pathname',
        b'M': 'Continue of last file',
        b'N': 'Rename/symlink command',
        b'S': "`sparse' regular file",
        b'V': "`name' is tape/volume header name"
    }

    def __init__(self, filename):
        '''
        Открывает tar-архив `filename' и производит его предобработку
        (если требуется)
        '''
        self.filename = filename
        self.file = open(filename, "rb")
        self.file_info_array = []
        long_name = None

        while True:
            header = self.file.read(512)
            if header.strip(b'\0') == b'':
                break
            size = int(
                header[124:136].strip(b'\0').decode('utf-8', errors='ignore'),
                8
            )
            tflag = header[156:157]
            name = header[:100].strip(b'\0').decode('utf-8', errors='replace')
            if tflag == b'L':
                long_name_size = int(header[124:136].strip(b'\0'), 8)
                long_name_bytes = self.file.read(
                    (long_name_size + 511) // 512 * 512
                )[:long_name_size]
                long_name = long_name_bytes.decode('utf-8',
                                                   errors='ignore').strip()
                continue

            if long_name:
                name = long_name
                long_name = None

            name = name.replace('\x00', '').strip()

            self.file_info_array.append({
                "name": name,
                "size": size,
                "typeflag": tflag,
                "header": header
            })
            self.file.seek((size + 511) // 512 * 512, 1)

    def extract(self, dest=os.getcwd()):
        '''
        Распаковывает данный tar-архив в каталог `dest'
        '''
        self.file.seek(0)
        for initial in self.file_info_array:
            name = initial["name"]
            path = os.path.join(dest, name)

            if name.endswith("/"):
                os.makedirs(path, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)

                with open(path, "wb+") as f:
                    size = initial["size"]
                    f.write(self.file.read(size))
                    self.file.seek((512 - size % 512) % 512, 1)

    def files(self):
        '''
        Возвращает итератор имён файлов (с путями) в архиве
        '''
        long_name = None
        for initial in self.file_info_array:
            name = initial["name"]
            tflag = initial["typeflag"]

            if tflag == b'L':
                long_name_data = self.file.read(512)
                long_name = (long_name_data[:initial["size"]]
                             .decode('utf-8').strip(b'\0'))
                self.file.seek((512 - initial["size"] % 512) % 512, 1)
                continue

            if long_name:
                name = long_name
                long_name = None

            yield name

    def file_stat(self, filename):
        '''
        Возвращает информацию о файле `filename' в архиве.

        Пример (некоторые поля могут отсутствовать, подробности см. в описании
        формата tar):
        [
            ('Filename', '/NSimulator'),
            ('Type', 'Directory'),
            ('Mode', '0000755'),
            ('UID', '1000'),
            ('GID', '1000'),
            ('Size', '0'),
            ('Modification time', '29 Mar 2014 03:52:45'),
            ('Checksum', '5492'),
            ('User name', 'victor'),
            ('Group name', 'victor')
        ]
        '''
        if filename not in self.files():
            raise ValueError(filename)

        for initial in self.file_info_array:
            if initial["name"] == filename:
                header = initial["header"]
                size = initial["size"]
                mode = header[100:108].strip(b'\0').decode()
                uid = int(header[108:116].strip(b'\0'), 8)
                gid = int(header[116:124].strip(b'\0'), 8)
                mtime = int(header[136:148].strip(b'\0'), 8)
                file_type = self._FILE_TYPES.get(header[156:157])
                chksum = int(header[148:155].strip(b'\0'), 8)
                uname = header[265:297].strip(b'\0').decode("utf-8")
                gname = header[297:329].strip(b'\0').decode("utf-8")

                info = [
                    ('Filename', filename),
                    ('Type', file_type),
                    ('Mode', mode),
                    ('UID', str(uid)),
                    ('GID', str(gid)),
                    ('Size', str(size)),
                    ('Modification time', time.strftime('%d %b %Y %H:%M:%S',
                                                        time.gmtime(mtime))),
                    ('Checksum', str(chksum)),
                    ('Username', uname),
                    ('Groupname', gname),
                ]

                return info


def print_file_info(stat, f=sys.stdout):
    max_width = max(map(lambda s: len(s[0]), stat))
    for field in stat:
        print("{{:>{}}} : {{}}".format(max_width).format(*field), file=f)


def main():
    parser = argparse.ArgumentParser(
        usage='{} [OPTIONS] FILE'.format(os.path.basename(sys.argv[0])),
        description='Tar extractor')
    parser.add_argument('-l', '--list', action='store_true', dest='ls',
                        help='list the contents of an archive')
    parser.add_argument('-x', '--extract', action='store_true', dest='extract',
                        help='extract files from an archive')
    parser.add_argument('-i', '--info', action='store_true', dest='info',
                        help='get information about files in an archive')
    parser.add_argument('fn', metavar='FILE',
                        help='name of an archive')

    args = parser.parse_args()
    if not (args.ls or args.extract or args.info):
        sys.exit("Error: action must be specified")

    try:
        tar = TarParser(args.fn)

        if args.info:
            for fn in sorted(tar.files()):
                print_file_info(tar.file_stat(fn))
                print()
        elif args.ls:
            for fn in sorted(tar.files()):
                print(fn)

        if args.extract:
            tar.extract()
    except Exception as e:
        sys.exit(e)


if __name__ == '__main__':
    main()
