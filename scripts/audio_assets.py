"""Names and stdlib container checks for offline pronunciation assets."""

import io
import re
import struct
import wave


AUDIO_TYPES = {'wav': 'audio/wav', 'ogg': 'audio/ogg'}
WINDOWS_RESERVED_STEMS = {'aux', 'con', 'nul', 'prn'}
ASSET_PATTERN = re.compile(r'audio/([a-z]+|x_(?:[0-9a-f]{2})+)(--[1-9][0-9]*)?\.(wav|ogg)')
OGG_PAGE = struct.Struct('<4sBBqIIIB')


def _stem(word: str) -> str:
    if not word:
        raise ValueError('音频词形不能为空。')
    word = word.lower()
    if re.fullmatch('[a-z]+', word) and word not in WINDOWS_RESERVED_STEMS:
        return word
    return 'x_' + word.encode('utf-8').hex()


def asset_path(word: str, file_format: str, example_number: int | None = None) -> str:
    if file_format not in AUDIO_TYPES:
        raise ValueError(f'不支持的音频格式：{file_format}')
    if example_number is not None and (type(example_number) is not int or example_number < 1):
        raise ValueError('音频例句序号应为正整数。')
    suffix = '' if example_number is None else f'--{example_number}'
    return f'audio/{_stem(word)}{suffix}.{file_format}'


def audio_filename(asset: str) -> str:
    """Return the canonical basename or reject an invalid asset path."""
    match = ASSET_PATTERN.fullmatch(asset)
    if not match:
        raise ValueError(f'无效音频路径：{asset}')
    stem = match[1]
    if stem.startswith('x_'):
        word = bytes.fromhex(stem[2:]).decode('utf-8')
    else:
        word = stem
    if _stem(word) != stem:
        raise ValueError(f'无效音频路径：{asset}')
    return asset.removeprefix('audio/')


def matching_opus_synthesis(entry: dict, text: str, override: list[str] | None) -> bool:
    return (
        entry.get('synthesisText') == text
        and entry.get('phonemeOverride') == override
        and (override is None or entry.get('phonemes') == [override])
    )


def matching_wav_synthesis(entry: dict, text: str, override: list[str] | None,
                           phonemizer: str = 'en-us') -> bool:
    # Early WAV rows stored actual phonemes but no dialect or explicit override field.
    return (
        entry.get('synthesisText') == text
        and entry.get('phonemizer', phonemizer) == phonemizer
        and entry.get('phonemeOverride', override) == override
        and (override is None or entry.get('phonemes') == [override])
    )


def _ogg_crc_table():
    # Ogg uses the non-reflected CRC-32 polynomial 0x04c11db7.
    table = []
    for byte in range(256):
        value = byte << 24
        for _ in range(8):
            high_bit = value & 0x80000000
            value = (value << 1) & 0xffffffff
            if high_bit:
                value ^= 0x04c11db7
        table.append(value)
    return tuple(table)


OGG_CRC_TABLE = _ogg_crc_table()


def _ogg_crc(page: bytes) -> int:
    checksum = 0
    for byte in page[:22] + b'\0' * 4 + page[26:]:
        checksum = ((checksum << 8) & 0xffffffff) ^ OGG_CRC_TABLE[(checksum >> 24) ^ byte]
    return checksum


def _opus_duration(data: bytes) -> float:
    # RFC 7845 records the final PCM position at 48 kHz, regardless of the input sample rate.
    offset = 0
    expected_sequence = 0
    packets = 0
    continues_packet = False
    last_granule = 0
    while offset < len(data):
        lace_start = offset + OGG_PAGE.size
        if lace_start > len(data):
            break
        capture, version, flags, granule, serial, sequence, checksum, count = OGG_PAGE.unpack_from(data, offset)
        body_start = lace_start + count
        lacing = data[lace_start:body_start]
        end = body_start + sum(lacing)
        if (capture != b'OggS' or version != 0 or flags & ~7 or not count
                or end > len(data) or sequence != expected_sequence or granule < -1):
            break
        if expected_sequence == 0:
            stream_serial = serial
        if (serial != stream_serial or bool(flags & 1) != continues_packet
                or bool(flags & 2) != (expected_sequence == 0) or
                _ogg_crc(data[offset:end]) != checksum):
            break
        body = data[body_start:end]
        if expected_sequence == 0:
            if lacing != b'\x13' or not body.startswith(b'OpusHead\x01') or body[9] not in (1, 2) or body[18] != 0:
                break
            pre_skip = int.from_bytes(body[10:12], 'little')
        elif expected_sequence == 1 and not body.startswith(b'OpusTags'):
            break
        if granule != -1:
            if granule < last_granule:
                break
            last_granule = granule
        packets += sum(size < 255 for size in lacing)
        continues_packet = lacing[-1] == 255
        if flags & 4:
            if end == len(data) and packets >= 3 and not continues_packet and granule > pre_skip:
                return (granule - pre_skip) / 48000
            break
        expected_sequence += 1
        offset = end
    raise ValueError('无效或不完整的 Ogg Opus 音频。')


def audio_duration(data: bytes, extension: str) -> float:
    """Check a complete managed clip and return its playback duration in seconds."""
    if extension == '.ogg':
        duration = _opus_duration(data)
    elif extension == '.wav':
        try:
            with wave.open(io.BytesIO(data), 'rb') as sound:
                frames = sound.getnframes()
                if len(sound.readframes(frames)) != frames * sound.getnchannels() * sound.getsampwidth():
                    raise ValueError('WAV 音频不完整。')
                duration = frames / sound.getframerate()
        except (wave.Error, EOFError) as error:
            raise ValueError('无效 WAV 音频。') from error
    else:
        raise ValueError(f'不支持的音频扩展名：{extension}')
    if not .15 < duration < 30:
        raise ValueError(f'无效音频时长：{duration:.3f} 秒。')
    return duration

def verify_voice(directory, files):
    """Check the voice weights, configuration and attribution before loading."""
    import hashlib
    for item in files:
        path = directory / item['name']
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError(f'语音资源缺失或与登记版本不符：{path.name}')
