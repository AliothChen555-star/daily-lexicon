"""Synthesize changed pronunciation assets and checkpoint the offline manifest."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

from audio_assets import verify_voice, audio_duration, audio_filename, matching_opus_synthesis
from content_core import ROOT, atomic_json, read_json


OVERRIDES = {
    'suspect': 'səspˈɛkt.', 'transport': 'tɹˈænspɔːɹt.', 'dictate': 'dˈɪkteɪt.',
    'live': 'lˈɪv.', 'use': 'jˈuːz.', 'house': 'hˈaʊs.',
    'frequent': 'fɹˈiːkwənt.', 'coordinate': 'koʊˈɔːɹdɪneɪt.',
    'legitimate': 'lɪdʒˈɪtəmət.', 'replicate': 'ɹˈɛplɪkeɪt.',
    'graduate': 'ɡɹˈædʒuˌeɪt.', 'route': 'ɹˈuːt.',
    'download': 'dˈaʊnloʊd.', 'upload': 'ʌplˈoʊd.', 'update': 'ʌpdˈeɪt.',
    'online': 'ˌɑːnlˈaɪn.',
    'excerpt': 'ˈɛksɜːɹpt.', 'convict': 'kənvˈɪkt.',
    'affiliate': 'ɐfˈɪlɪʲət.', 'refund': 'ɹˈiːfʌnd.',
    'glossary': 'ɡlˈɑːsɚɹi.', 'longitude': 'lˈɑːndʒətuːd.', 'peninsula': 'pənˈɪnsələ.',
    'console': 'kənsˈoʊl.',
}

OPUS_OPTIONS = (
    '-map_metadata', '-1', '-ar', '24000', '-ac', '1',
    '-c:a', 'libopus', '-threads', '1', '-application', 'voip',
    '-b:a', '20k', '-vbr', 'on', '-compression_level', '8',
    '-frame_duration', '20', '-f', 'ogg',
)
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
ENCODING_BATCH_SIZE = 64
MANIFEST_CHECKPOINT_INTERVAL = 512


@dataclass(frozen=True)
class Clip:
    target: Path
    text: str
    synthesis_text: str
    override: list[str] | None
    phonemizer: str | None


@contextmanager
def generation_lock(directory):
    key = hashlib.sha256(os.path.normcase(str(directory)).encode()).hexdigest()
    lock = Path(tempfile.gettempdir()) / f'daily-lexicon-audio-{key}.lock'
    with lock.open('a+b') as stream:
        try:
            if os.name == 'nt':
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(f'该目录已有音频生成进程：{directory}') from error
        yield


def load_voice(voice_directory, workers):
    from onnxruntime import InferenceSession, SessionOptions
    from piper import PiperVoice, SynthesisConfig
    from piper.config import PiperConfig

    model = voice_directory / 'en_US-ljspeech-medium.onnx'
    options = SessionOptions()
    options.intra_op_num_threads = 1 if workers > 1 else 2
    session = InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
    voice = PiperVoice(session=session, config=PiperConfig.from_dict(read_json(model.with_suffix('.onnx.json'))))
    config = SynthesisConfig(length_scale=1.04, noise_scale=0.5, noise_w_scale=0.65)
    return voice, config


def clip_settings(target, text, annotation, phonemizer):
    if target.name == 'read.wav':
        return Clip(target, text, 'reed.', None, phonemizer)
    if target.suffix == '.wav' and target.stem in OVERRIDES:
        return Clip(target, text, text, list(OVERRIDES[target.stem]), phonemizer)

    synthesis_text = annotation.get('synthesisText', text)
    override = annotation.get('audioPhonemes')
    if not isinstance(synthesis_text, str) or not synthesis_text.strip():
        raise ValueError(f'合成文本不能为空：{target.name}')
    if override is not None and (
        not isinstance(override, list) or not override
        or any(not isinstance(character, str) or len(character) != 1 for character in override)
    ):
        raise ValueError(f'音素覆盖应为音素字符列表：{target.name}')
    return Clip(target, text, synthesis_text, override, phonemizer)


def matching_entry(clip, entry):
    target = clip.target
    if not entry or entry.get('text') != clip.text or not target.is_file():
        return False
    if target.suffix == '.ogg':
        if not matching_opus_synthesis(entry, clip.synthesis_text, clip.override):
            return False
        if clip.phonemizer is not None and entry.get('phonemizer') != clip.phonemizer:
            return False
    elif entry.get('synthesisText') != clip.synthesis_text or (
        clip.override is not None and entry.get('phonemes') != [clip.override]
    ):
        return False
    audio = target.read_bytes()
    if hashlib.sha256(audio).hexdigest() != entry.get('sha256'):
        return False
    try:
        return round(audio_duration(audio, target.suffix), 3) == entry.get('seconds')
    except ValueError:
        return False


def scan_targets(content, directory, entries, phonemizers=None, opus_phonemizer=None):
    phonemizers = phonemizers or {}
    pending = []
    seen = set()
    for word in content['words']:
        clips = [(word, word['word'] + '.')]
        clips.extend((example, example['en']) for example in word['examples'])
        for annotation, text in clips:
            name = audio_filename(annotation['audio'])
            if name in seen:
                raise ValueError(f'多个词卡或例句使用同一音频文件：{name}')
            seen.add(name)
            target = directory / name
            if target.is_symlink():
                raise ValueError(f'音频路径是符号链接：{name}')
            fallback = opus_phonemizer if target.suffix == '.ogg' else None
            clip = clip_settings(target, text, annotation, phonemizers.get(word['source'], fallback))
            if matching_entry(clip, entries.get(name)):
                continue
            if target.suffix == '.wav' and target.exists():
                raise ValueError(f'保留现有 WAV：{name} 与清单不符。请核对或备份后移走旧文件再生成。')
            pending.append(clip)
    return len(seen), pending


def phonemize_batch(voice, targets, default_phonemizer):
    # Piper stores the eSpeak dialect on the voice. Prepare phonemes on one thread
    # so the worker pool runs inference over fixed input without changing its dialect.
    for clip in targets:
        voice.config.espeak_voice = clip.phonemizer or default_phonemizer
        if clip.override is not None:
            unknown = sorted(set(clip.override).difference(voice.config.phoneme_id_map))
            if unknown:
                raise ValueError(f'Piper 声线不支持这些覆盖音素：{clip.target.name}，{unknown!r}')
        phonemes = [clip.override] if clip.override is not None else voice.phonemize(clip.synthesis_text)
        row = {
            'file': clip.target.name, 'text': clip.text,
            'synthesisText': clip.synthesis_text, 'phonemes': phonemes,
        }
        if clip.target.suffix == '.ogg':
            row['phonemizer'] = voice.config.espeak_voice
            if clip.override is not None:
                row['phonemeOverride'] = clip.override
        yield clip.target, row


def synthesize(item, voice, config):
    import numpy as np

    target, row = item
    frames = []
    for phonemes in row['phonemes']:
        if not phonemes:
            continue
        array = voice.phoneme_ids_to_audio(voice.phonemes_to_ids(phonemes), config)
        peak = float(np.max(np.abs(array)))
        if peak > 0:
            array = array / peak
        frames.append((np.clip(array, -1, 1) * 32767).astype('<i2').tobytes())
    return target, b''.join(frames), row


def encode_opus(clips, sample_rate, ffmpeg):
    # One FFmpeg process encodes a whole batch. Trim the shared PCM input at
    # exact sample boundaries, with a separate encoder and container per clip.
    filters = ['[0:a:0]asplit=' + str(len(clips)) + ''.join(f'[source{i}]' for i in range(len(clips)))]
    offset = 0
    outputs = []
    for i, (_, pcm) in enumerate(clips):
        end = offset + len(pcm) // 2
        filters.append(f'[source{i}]atrim=start_sample={offset}:end_sample={end},asetpts=PTS-STARTPTS[clip{i}]')
        outputs.extend(('-map', f'[clip{i}]', *OPUS_OPTIONS, f'{i}.ogg'))
        offset = end

    command = [
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-filter_complex_threads', '1',
        '-f', 's16le', '-ar', str(sample_rate), '-ac', '1', '-i', 'pipe:0',
        '-filter_complex', ';'.join(filters), *outputs,
    ]
    with tempfile.TemporaryDirectory(prefix='daily-lexicon-opus-') as temporary:
        subprocess.run(
            command, input=b''.join(pcm for _, pcm in clips), cwd=temporary,
            check=True, timeout=180, creationflags=CREATE_NO_WINDOW,
        )
        return {target: (Path(temporary) / f'{i}.ogg').read_bytes() for i, (target, _) in enumerate(clips)}


def encode_wav(pcm, sample_rate):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as sound:
        sound.setparams((1, 2, sample_rate, 0, 'NONE', 'not compressed'))
        sound.writeframes(pcm)
    return buffer.getvalue()


def encode_batch(clips, sample_rate, ffmpeg):
    for target, pcm, _ in clips:
        seconds = len(pcm) / (sample_rate * 2)
        if not .15 < seconds < 30:
            raise ValueError(f'无效合成时长：{target.name}，{seconds:.3f} 秒。')
    opus_clips = [(target, pcm) for target, pcm, _ in clips if target.suffix == '.ogg']
    compact = encode_opus(opus_clips, sample_rate, ffmpeg) if opus_clips else {}
    for target, pcm, row in clips:
        audio = compact[target] if target.suffix == '.ogg' else encode_wav(pcm, sample_rate)
        duration = audio_duration(audio, target.suffix)
        if abs(duration - len(pcm) / (sample_rate * 2)) > .001:
            raise ValueError(f'编码后音频时长与合成结果不符：{target.name}')
        row['seconds'] = round(duration, 3)
        row['sha256'] = hashlib.sha256(audio).hexdigest()
        yield target, audio, row


def publish_audio(target, audio):
    fd, name = tempfile.mkstemp(dir=target.parent, prefix='audio-', suffix='.tmp')
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(audio)
        if target.suffix == '.wav':
            # Creating a hard link to a finished file is atomic and cannot overwrite a WAV.
            os.link(temporary, target)
        else:
            temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def generate(args, directory):
    manifest = directory / 'manifest.json'
    saved = read_json(manifest) if manifest.is_file() else []
    entries = {row['file']: row for row in saved}
    if len(saved) != len(entries):
        raise ValueError('现有音频清单含同名条目。')
    phonemizers = {}
    for file in sorted((ROOT / 'content/batches').glob('*.json')):
        batch = read_json(file)
        if phonemizer := batch.get('audioPhonemizer'):
            version = '.'.join(batch['version'].split('.')[:2])
            phonemizers['daily-lexicon-editorial-' + version] = phonemizer
    total, pending = scan_targets(read_json(args.content), directory, entries, phonemizers, args.phonemizer)
    queued = pending[:args.max_assets]
    if not queued:
        print(f'Matched {total - len(pending)} of {total} audio files. Remaining: {len(pending)}.', flush=True)
        return

    ffmpeg = None
    if any(clip.target.suffix == '.ogg' for clip in queued):
        ffmpeg = shutil.which(args.ffmpeg)
        if ffmpeg is None:
            raise ValueError('生成 Ogg Opus 音频需要包含 libopus 的 FFmpeg。')
        ffmpeg = str(Path(ffmpeg).resolve())
        version = subprocess.check_output(
            [ffmpeg, '-version'], encoding='utf-8', timeout=10, creationflags=CREATE_NO_WINDOW,
        ).splitlines()[0]
        print(f'{version}\nOgg Opus encoding: {OPUS_OPTIONS!r}', flush=True)

    verify_voice(args.voice_directory, read_json(ROOT / 'content/audio-provenance.json')['files'])
    voice, config = load_voice(args.voice_directory, args.workers)
    default_phonemizer = voice.config.espeak_voice

    license_directory = args.license_directory or directory.parent / 'licenses'
    license_directory.mkdir(parents=True, exist_ok=True)
    model_card = args.voice_directory / 'MODEL_CARD'
    target_card = license_directory / 'piper-ljspeech-model-card.txt'
    if not target_card.is_file() or target_card.read_bytes() != model_card.read_bytes():
        shutil.copy2(model_card, target_card)

    print(f'Reusing {total - len(pending)} files. Generating {len(queued)} of {len(pending)} pending files.', flush=True)
    run = partial(synthesize, voice=voice, config=config)
    completed = 0
    checkpointed = 0
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as workers:
            for start in range(0, len(queued), ENCODING_BATCH_SIZE):
                phonemes = list(phonemize_batch(voice, queued[start:start + ENCODING_BATCH_SIZE], default_phonemizer))
                clips = list(workers.map(run, phonemes))
                for target, audio, entry in encode_batch(clips, voice.config.sample_rate, ffmpeg):
                    publish_audio(target, audio)
                    entries[target.name] = entry
                    completed += 1
                if completed - checkpointed >= MANIFEST_CHECKPOINT_INTERVAL or completed == len(queued):
                    atomic_json(manifest, list(entries.values()))
                    checkpointed = completed
                print(f'Audio ready: {total - len(pending) + completed}/{total}', flush=True)
    finally:
        if completed != checkpointed:
            atomic_json(manifest, list(entries.values()))
    print(f'Generated {completed} files. Remaining: {len(pending) - completed}.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--voice-directory', type=Path, default=ROOT / '.toolchain/voice')
    parser.add_argument('--content', type=Path, default=ROOT / 'src/data/content.json')
    parser.add_argument('--audio-directory', type=Path, default=ROOT / 'public/audio')
    parser.add_argument('--license-directory', type=Path)
    parser.add_argument('--ffmpeg', default='ffmpeg')
    parser.add_argument('--phonemizer', help='default eSpeak dialect for Ogg clips without a batch-specific dialect')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--max-assets', type=int, help='stop after generating this many pending assets')
    args = parser.parse_args()
    if args.workers < 1 or (args.max_assets is not None and args.max_assets < 0):
        parser.error('--workers must be positive and --max-assets must be non-negative')
    directory = args.audio_directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with generation_lock(directory):
            generate(args, directory)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
