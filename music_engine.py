"""ACE-Step 1.5 synthesis via documented ace-server API or existing GGML CLI.

Based on Goodneighbor Blues' proven ace-lm -> ace-synth Vulkan strategy.
No arbitrary shell execution, no bundling of third-party model weights.
"""
from __future__ import annotations

import json
import math
import array
import os
import re
import secrets
import shutil
import sys
import subprocess
import tempfile
import threading
import time
import signal
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from suno import SunoPackage
from audio_checks import preflight, lyric_density, duration_report, render_summary

FORMATS = {"mp3": ["-c:a", "libmp3lame", "-b:a", "256k"],
           "flac": ["-c:a", "flac"],
           "wav": ["-c:a", "pcm_s24le"],
           "ogg": ["-c:a", "libvorbis", "-q:a", "6"],
           "m4a": ["-c:a", "aac", "-b:a", "256k"]}
DEFAULT_NEGATIVE = "synthpop, EDM, trap beats, glossy autotune, orchestral film music"
_AUD_LOCK = threading.Lock()  # In-process mutex. Server worker also serializes via its queue.


@dataclass(frozen=True)
class MusicConfig:
    engine: str = "ace"
    mode: str = "server"  # 'server' or 'cli'
    server_url: str = "http://127.0.0.1:8080"
    lm_executable: str = ""
    synth_executable: str = ""
    model_dir: str = ""
    device: str = "Vulkan0"
    seconds: int = 210
    bpm: int = 72
    timesignature: str = ""  # Auto: runner resolves from caption; supported numerators 2/3/4/6
    key: str = "E"
    scale: str = "major"
    music_model: str = "acestep-v15-turbo-Q8_0.gguf"
    lm_model: str = "acestep-5Hz-lm-0.6B-Q8_0.gguf"
    lock_path: str = ""  # Legacy field; no shared lock is used.
    auto_filename: bool = False
    filename: str = ""
    output_format: str = "mp3"
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"


MINIMAX_RUNTIME = Path.home()/'.local/share/music-benchmark'
MINIMAX_MODELS = Path.home()/'.local/share/models/music/minimax-music3-comfy'
MINIMAX_FILES = ('text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors',
                 'diffusion_models/minimax_music3_dit_int8_convrot.safetensors', 'vae/minimax_music3_dav.safetensors')


def verify_audio_engine(config):
    if config.engine == 'ace': return verify_ace(config)
    if config.engine != 'minimax': raise ValueError('Unknown audio engine')
    python = MINIMAX_RUNTIME/'venv/bin/python'
    required = [python, MINIMAX_RUNTIME/'ComfyUI-v0.46.0/comfy_extras/nodes_minimax_music.py',
                MINIMAX_MODELS/'source-manifest.json', Path(__file__).with_name('minimax_worker.py')]
    required += [MINIMAX_MODELS/name for name in MINIMAX_FILES]
    for path in required:
        if not path.is_file(): raise FileNotFoundError(f'MiniMax local installation missing: {path}. No automatic downloads.')
    return {'engine':'minimax', 'runtime':str(python), 'models':str(MINIMAX_MODELS), 'duration':'maximum only; may end early'}


def audio_preflight(song, config):
    if config.engine == 'ace':
        return preflight(song.lyrics,song.style,config.seconds,config.bpm,config.timesignature)
    density=lyric_density(song.lyrics,config.seconds)
    return {'density':density, 'warnings':(['Lyrics may be crowded for the requested maximum duration.'] if density['warning'] else []),
            'timing':'MiniMax uses timing and key from Style only; duration is a maximum.'}


MAX_STINGER_SECONDS = 30
STINGER_TARGETS = (5, 10, 20, 30)


class StingerCodecPadding(ValueError):
    """The source meets the cap, but an encoded take exceeds it."""
# Separate from full-song creative presets. Use the same underlying MiniMax sampler.
STINGER_STYLES = {
    'groove': ('Groove metal', 100, 2,
               'Recorded high-gain guitar amps, down-tuned palm-muted low-string chugs with a syncopated pickup to a ringing power chord. Electric bass doubles the riff. Human-played acoustic metal kit, half-time groove, opening hi-hats and a short tom fill into the last hit.'),
    'thrash': ('Thrash metal', 200, 4,
               'Recorded high-gain guitar amps, fast downpicked eighths, a short gallop and a chromatic power-chord turnaround. Picked electric bass doubles the riff. Human-played acoustic thrash kit, bright ride accents, fast double bass drums and a short tom fill into the last hit.'),
}


def _minimax_request(style, lyrics, max_seconds):
    return dict(caption=style,lyrics=lyrics,seed=secrets.randbelow(2147483647),
                max_duration=max_seconds,cfg_scale=1.7,top_k=50,steps=30,cfg=1.7,sampler='euler',scheduler='simple',
                tiled_vae=dict(tile_size=1536,overlap=64))


def make_minimax_request(song, config):
    if not song.lyrics.strip() or not song.style.strip(): raise ValueError('Lyrics and Style are required')
    if not 30 <= config.seconds <= 360: raise ValueError('MiniMax maximum duration must be 30–360 seconds')
    return _minimax_request(song.style, song.lyrics, config.seconds)


def _stinger_package(style, target):
    if style not in STINGER_STYLES or type(target) is not int or target not in STINGER_TARGETS:
        raise ValueError('Choose a supported metal stinger style and target')
    name, bpm, bars_per_phrase, sound = STINGER_STYLES[style]
    repeats = {5: 1, 10: 2, 20: 4, 30: 6}[target]
    bars = bars_per_phrase * repeats
    end = bars * 4 * 60 / bpm
    repeat = 'Play it once' if repeats == 1 else f'Play the same riff for {repeats} passes'
    caption = (
        f'Global Metadata: {name} instrumental bumper. {bpm} BPM, 4/4. {sound}\n'
        'Guitar, bass and acoustic drums only. No synths, electronics, 808s or programmed beats.\n'
        'Vocal Details: No vocals, voices, lyrics, rapping, or spoken words.\n'
        f'Arrangement: Start with the full band on beat one, no count-in. One recognizable '
        f'{bars_per_phrase}-bar riff only. {repeat} ({bars} bars total). '
        f'On the next downbeat around {end:.1f} seconds, hit the final power chord and crash cymbal together. '
        'Cut the riff and drums on that hit. Let the chord decay briefly, then silence and end the clip. '
        'No solo, section changes, fade-out, or second ending.'
    )
    return SunoPackage(f'{name} stinger {target}s', '', caption, '')


def _minimax_audio(req, conf, target, notice, cancelled, deadline, *, stinger=False):
    verify_audio_engine(conf)
    request=target.parent/'request.json'
    request.write_text(json.dumps(req,ensure_ascii=False,indent=2),encoding='utf-8')
    if stinger:
        notice('MiniMax local ROCm: instrumental requested with empty lyrics; 30-second cap, approximate target.')
    else:
        notice('MiniMax local ROCm: duration is a maximum; the song may end substantially earlier. Lyrics and Style only; no reference/stem input or separate Exclude Styles control.')
    _run([str(MINIMAX_RUNTIME/'venv/bin/python'),str(Path(__file__).with_name('minimax_worker.py')),str(request),str(target)],
         max(.01,deadline-time.monotonic()),notice,cancelled,target.parent/'minimax.log',target.parent/'status.txt')
    if not target.is_file() or target.stat().st_size<4096: raise RuntimeError('MiniMax produced no valid WAV; see minimax.log')


def safe_song_filename(title: str) -> str:
    value = re.sub(r"[^A-Za-z0-9 _.-]", "", title).strip(" ._")[:90]
    return value or "untitled-song"


def unused_audio_path(directory, title, fmt):
    index=1
    while True:
        suffix='' if index==1 else f'-{index}'
        path=directory/(title+suffix+'.'+fmt)
        if not path.exists() and not path.with_suffix(path.suffix+'.recipe.json').exists(): return path
        index+=1


def check_tool(path: str) -> str:
    if not path:
        raise FileNotFoundError("A required audio tool path is missing")
    found = shutil.which(path) or (str(Path(path).expanduser()) if Path(path).expanduser().is_file() else "")
    if not found:
        raise FileNotFoundError(f"Required program not found: {path}")
    return str(found)


def verify_ace(config: MusicConfig) -> dict:
    """Probe an actual service or check installed CLI/model files. No automatic downloads."""
    if config.mode == 'server':
        if not config.server_url.startswith(('http://127.0.0.1:', 'http://localhost:', 'https://')):
            raise ValueError("Use an SSH tunnel to reach a remote ACE-Step server securely")
        req = urllib.request.Request(config.server_url.rstrip('/') + '/props')
        with urllib.request.urlopen(req, timeout=15) as response:
            props = json.load(response)
        return {'mode':'server', 'status':props.get('status', {}), 'url':config.server_url}
    if config.mode != 'cli':
        raise ValueError('Unknown music backend')
    found = {'mode':'cli', 'lm':check_tool(config.lm_executable),
             'synth':check_tool(config.synth_executable), 'models':str(Path(config.model_dir).expanduser())}
    directory = Path(config.model_dir).expanduser()
    if not directory.is_dir():
        raise FileNotFoundError(f'ACE model directory not found: {directory}')
    names = (config.lm_model,'Qwen3-Embedding-0.6B-Q8_0.gguf',config.music_model,'vae-BF16.gguf')
    # Existing Goodneighbor Blues ace.cpp build resolves model selection inside --models.
    found['model_files'] = [p.name for p in directory.glob('*.gguf')]
    missing = [name for name in names if not (directory / name).is_file()]
    if missing:
        raise FileNotFoundError('Missing audio models: ' + ', '.join(missing))
    if not found['model_files']:
        raise FileNotFoundError(f'No GGUF models found under {directory}')
    found['expected'] = list(names)
    return found


def make_ace_request(song: SunoPackage, config: MusicConfig) -> dict:
    if not song.lyrics.strip() or not song.style.strip():
        raise ValueError('Approve a complete lyrics and style package before generating audio')
    if not (30 <= config.seconds <= 600 and 45 <= config.bpm <= 260):
        raise ValueError('Duration must be 30–600 seconds and BPM 45–260')
    if config.scale not in ('major', 'minor'):
        raise ValueError('Unknown musical scale')
    if config.timesignature not in ('','2','3','4','6'):raise ValueError('Choose Auto or a supported meter numerator: 2, 3, 4, 6')
    if len(song.lyrics)>20000:raise ValueError('Lyrics exceed the 20,000-character limit. Shorten them explicitly; no lyrics were truncated or sent.')
    sft = 'sft' in config.music_model.lower()
    return {
        'caption': song.style[:2500], 'lyrics': song.lyrics,
        'duration': config.seconds, 'bpm':config.bpm, 'keyscale':config.key + ' ' + config.scale,
        'vocal_language':'en', 'timesignature':config.timesignature, 'lm_batch_size':1, 'synth_batch_size':1,
        'lm_model':config.lm_model, 'synth_model':config.music_model, 'output_format':'mp3',
        'lm_seed':secrets.randbelow(2147483647), 'mp3_bitrate':192,
        'inference_steps': 50 if sft else 8, 'shift':1.0 if sft else 3.0,
        'guidance_scale':1.0, 'lm_cfg_scale':2.5,
        'lm_negative_prompt': (song.exclude_styles or DEFAULT_NEGATIVE)[:2000],
        'seed':secrets.randbelow(2147483647),
    }


def _run(args, timeout, notice, cancelled=None, log_path=None, status_path=None):
    notice('Running ' + Path(args[0]).name + ' ...')
    if cancelled and cancelled(): raise RuntimeError('Audio generation canceled')
    env = dict(os.environ)
    with (Path(log_path).open('wb') if log_path else tempfile.TemporaryFile()) as log:
        process = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        deadline = time.monotonic() + timeout
        last_status = None
        try:
            while process.poll() is None:
                if cancelled and cancelled(): raise RuntimeError('Audio generation canceled')
                if time.monotonic() >= deadline: raise TimeoutError('Audio stage timed out')
                if status_path and status_path.is_file():
                    status=status_path.read_text().strip()
                    if status and status!=last_status: notice(status); last_status=status
                time.sleep(.1)
            if process.returncode:
                raise RuntimeError(f'Audio command exited {process.returncode}; see {log_path or "runtime log"}')
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL); process.wait()


def _server_audio(req:dict, conf:MusicConfig, target:Path, notice):
    url=conf.server_url.rstrip('/')
    if not url.startswith(('http://127.0.0.1:', 'http://localhost:', 'https://')):
        raise ValueError('Use a localhost SSH tunnel for remote ACE servers')
    notice('Sending approved lyrics and music caption to ACE-Step...')
    payload=json.dumps(req).encode('utf-8')
    first=urllib.request.Request(url+'/lm', data=payload, headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(first, timeout=600) as r:
        enriched=json.load(r)
    if not isinstance(enriched, list) or len(enriched)!=1 or not isinstance(enriched[0],dict):
        raise RuntimeError('ACE-Step /lm did not return exactly one enriched request')
    # A model may attempt to rewrite supplied lyrics. Preserve user-approved text and creative direction.
    enriched[0].update({'lyrics':req['lyrics'], 'caption':req['caption']})
    notice('Synthesizing instrumentation and vocals through ACE-Step...')
    second=urllib.request.Request(url+'/synth?wav=1', data=json.dumps(enriched[0]).encode('utf-8'),
                                  headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(second, timeout=1800) as r, target.open('wb') as out:
        content_type=r.headers.get('Content-Type','').lower()
        if 'audio/' not in content_type and 'octet-stream' not in content_type:
            raise RuntimeError(f'ACE-Step returned unexpected audio response {content_type}')
        bytes_read=0
        while True:
            part=r.read(1024*1024)
            if not part:break
            bytes_read+=len(part)
            if bytes_read>700*1024*1024:
                raise ValueError('Generated audio exceeds maximum supported size')
            out.write(part)
    if target.stat().st_size<4096:
        raise RuntimeError('ACE-Step returned an empty or truncated audio file')


def _cli_audio(req:dict, conf:MusicConfig, target:Path, notice, cancelled=None, deadline=None):
    verify_ace(conf)
    lm=check_tool(conf.lm_executable)
    synth=check_tool(conf.synth_executable)
    models=Path(conf.model_dir).expanduser().resolve()
    if not models.is_dir():
        raise FileNotFoundError(f'ACE model directory not found: {models}')
    base=target.parent/'request.json'
    base.write_text(json.dumps(req), encoding='utf-8')
    _run([lm,'--models',str(models),'--request',str(base),'--device',conf.device],min(300,deadline-time.monotonic()) if deadline else 300,notice,cancelled,target.parent/'lm.log')
    stage=base.with_name('request0.json')
    if not stage.is_file():
        raise RuntimeError('ACE-Step language stage did not create request0.json')
    enriched=json.loads(stage.read_text())
    if not isinstance(enriched,dict) or not enriched.get('audio_codes'):
        raise RuntimeError('Language stage returned no audio codes')
    # Preserve every approved request field; retain generated composition codes.
    enriched.update({k:v for k,v in req.items() if not (k=="timesignature" and not v)})
    stage.write_text(json.dumps(enriched),encoding='utf-8')
    _run([synth,'--models',str(models),'--request',str(stage),
          '--device',conf.device,'--vae-chunk','128','--vae-overlap','32'],min(570,deadline-time.monotonic()) if deadline else 570,notice,cancelled,target.parent/'synth.log')
    produced=stage.with_name('request00.mp3')
    if not produced.is_file():
        raise RuntimeError('ACE-Step synthesis stage did not create request00.mp3')
    if produced.stat().st_size < 4096:
        raise RuntimeError('ACE-Step produced an empty audio file')
    shutil.copyfile(produced,target)


def _export_check(cancelled, deadline):
    if cancelled and cancelled():
        raise RuntimeError('Audio export canceled')
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError('Audio export timed out')


def _export_budget(deadline, maximum=300):
    return maximum if deadline is None else max(.01, min(maximum, deadline-time.monotonic()))


def _measure_samples(raw, cancelled=None, deadline=None):
    """Measure decoded float32 sample peaks, not reconstructed true peaks."""
    peak = 0.0
    count = 0
    with Path(raw).open('rb') as stream:
        while True:
            _export_check(cancelled, deadline)
            block = stream.read(262144)
            if not block: break
            if len(block) % 4:
                raise ValueError('Incomplete decoded audio samples')
            samples = array.array('f'); samples.frombytes(block)
            if sys.byteorder != 'little': samples.byteswap()
            for value in samples:
                if not math.isfinite(value):
                    raise ValueError('Audio contains nonfinite samples; export refused')
                peak = max(peak, abs(value))
            count += len(samples)
    if not count: raise ValueError('Decoded audio is empty')
    return {'sample_peak_linear':peak,
            'sample_peak_dbfs':20*math.log10(peak) if peak else None,
            'channel_samples':count, 'silent':peak == 0.0}


def convert_audio(source:Path, output:Path, fmt:str, ffmpeg:str='ffmpeg', ffprobe:str='ffprobe',
                  cancelled=None, deadline=None, progress=None, *, stinger=False) -> dict:
    """Preserve source; attenuate only full-scale/overshooting exports.

    Constant gain preserves dynamics. -1 dBFS is the target sample peak when
    attenuation is needed, not a normalization target and not a true-peak claim.
    Lossy output is decoded and checked too; at most one corrective re-encode.
    """
    notice = progress or (lambda _: None)
    _export_check(cancelled, deadline)
    if fmt not in FORMATS: raise ValueError(f'Unsupported format {fmt}')
    source=Path(source); output=Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'Export already exists: {output}')
    if not source.is_file() or source.stat().st_size < 4096:
        raise FileNotFoundError('No valid rendered audio to export')
    encoder=check_tool(ffmpeg); probe=check_tool(ffprobe)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='music-export-',dir=str(output.parent)) as scratch:
        work=Path(scratch)
        info=work/'probe.json'
        _run([probe,'-v','error','-select_streams','a:0','-show_entries',
              'format=duration:stream=codec_type,sample_rate,channels','-of','json','-o',str(info),str(source)],
             _export_budget(deadline,20),lambda _:None,cancelled,work/'probe.log')
        report=json.loads(info.read_text()); streams=report.get('streams',[])
        if not streams: raise ValueError('Rendered file does not contain valid audio')
        rate=int(streams[0].get('sample_rate',0)); channels=int(streams[0].get('channels',0))
        if rate<=0 or channels<=0: raise ValueError('Invalid audio sample rate or channels')
        def measure(path, label):
            _export_check(cancelled,deadline)
            raw=work/(label+'.f32')
            _run([encoder,'-v','error','-nostdin','-y','-i',str(path),'-map','0:a:0',
                  '-vn','-c:a','pcm_f32le','-f','f32le',str(raw)],
                 _export_budget(deadline),lambda _:None,cancelled,work/(label+'.log'))
            stats=_measure_samples(raw,cancelled,deadline); raw.unlink()
            return stats
        notice('Checking source audio sample peaks...')
        before=measure(source,'source')
        duration=before['channel_samples']/(rate*channels)
        if stinger:
            if duration < 1 or before['silent']:
                raise ValueError('MiniMax returned less than one second or only silence; no stinger exported')
            if duration > MAX_STINGER_SECONDS:
                raise ValueError('MiniMax exceeded 30 seconds; raw audio kept, not cut mid-riff')
        elif duration<10:
            raise ValueError('Rendered audio is shorter than 10 seconds')
        target=10**(-1/20)
        gain=target/before['sample_peak_linear'] if before['sample_peak_linear']>=1 else 1.0
        candidate=work/('encoded.'+fmt)
        for attempt in range(2):
            _export_check(cancelled,deadline)
            notice('Encoding '+fmt.upper()+' export...')
            filters=['-af',f'volume={gain:.15g}:precision=double'] if gain<1 else []
            _run([encoder,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(source),
                  '-map','0:a:0','-map_metadata','0','-vn',*filters,*FORMATS[fmt],str(candidate)],
                 _export_budget(deadline),lambda _:None,cancelled,work/'export.log')
            notice('Verifying exported audio sample peaks...')
            after=measure(candidate,'output')
            actual_duration=after['channel_samples']/(rate*channels)
            if stinger and actual_duration > MAX_STINGER_SECONDS:
                raise StingerCodecPadding('Encoded audio exceeds 30 seconds, though the raw audio meets the cap')
            if abs(actual_duration-duration)>.1:
                raise ValueError('Export changed audio duration by more than 0.1 seconds')
            if after['sample_peak_linear']<1: break
            if attempt: raise ValueError('Encoded output still reaches full scale; export refused')
            gain*=target/after['sample_peak_linear']
        gain_db=20*math.log10(gain)
        headroom={'measurement':'decoded sample peak; true peak not measured',
                  'policy':'constant attenuation only when decoded samples reach full scale',
                  'target_sample_peak_dbfs_when_attenuated':-1.0,
                  'gain_db':gain_db,'source':before,'export':after,
                  'encode_passes':attempt+1}
        _export_check(cancelled,deadline)
        # Atomic create without replacement, including a concurrent existing file.
        os.link(candidate,output)
    if gain<1:
        notice(f'Export attenuated {abs(gain_db):.2f} dB to prevent sample clipping; raw render unchanged. True peak not measured.')
    else:
        notice('Export sample peak checked; no gain change. True peak not measured.')
    return {'path':str(output),'duration_seconds':round(actual_duration,3),
            'source_duration_seconds':round(duration,3),'format':fmt,'headroom':headroom}


def generate_song(song:SunoPackage, conf:MusicConfig, directory:str|Path,
                  progress:Callable[[str],None]|None=None, cancelled=None) -> dict:
    return _generate_audio(song, conf, directory, progress, cancelled)


def generate_metal_stinger(style, target, conf:MusicConfig, directory:str|Path,
                           progress:Callable[[str],None]|None=None, cancelled=None, *, warm_session=None) -> dict:
    package = _stinger_package(style, target)
    # Preserve the caller's saved/full-song controls. Only export options are shared.
    conf = replace(conf, engine='minimax', mode='cli', seconds=MAX_STINGER_SECONDS,
                   auto_filename=True, filename='')
    return _generate_audio(package, conf, directory, progress, cancelled, stinger_target=target, warm_session=warm_session)


def _generate_audio(song, conf, directory, progress, cancelled, *, stinger_target=None, warm_session=None):
    stinger = stinger_target is not None
    notice=progress or (lambda _: None)
    if not _AUD_LOCK.acquire(blocking=False):
        raise RuntimeError('An audio render is already in progress; finish the current track first')
    deadline = time.monotonic()+900
    keep_available = False
    complete = False
    try:
        if cancelled and cancelled(): raise RuntimeError('Audio generation canceled')
        destination=Path(directory).expanduser()
        destination.mkdir(parents=True, exist_ok=True)
        if conf.engine not in ('ace','minimax'): raise ValueError('Unknown audio engine')
        if stinger:
            req = _minimax_request(song.style, '', MAX_STINGER_SECONDS)
        else:
            req=make_minimax_request(song,conf) if conf.engine=='minimax' else make_ace_request(song,conf)
        fmt=conf.output_format.lower()
        if fmt not in FORMATS:raise ValueError('Unknown audio export format')
        requested_format=fmt
        title=safe_song_filename(conf.filename or song.title)
        automatic=conf.auto_filename and not conf.filename
        output=unused_audio_path(destination,title,fmt) if automatic else destination/(title+'.'+fmt)
        if output.exists():
            raise FileExistsError(f'{output} already exists; rename the track or choose another folder')
        # Retain private requests and diagnostic logs, including failures.
        tmp = tempfile.mkdtemp(prefix='music-job-',dir=str(destination))
        encoded=Path(tmp)/('recording.wav' if conf.engine=='minimax' or conf.mode=='server' else 'recording.mp3')
        if warm_session is not None:
            verify_audio_engine(conf)
            worker=Path(__file__).with_name('minimax_warm_worker.py')
            if not worker.is_file() or not hasattr(os,'pidfd_open'):
                raise RuntimeError('Warm MiniMax worker is unavailable; turn off Keep loaded to use the regular engine')
            control=encoded.with_name('request.json')
            control.write_text(json.dumps(req,ensure_ascii=False,indent=2),encoding='utf-8')
            command=[str(MINIMAX_RUNTIME/'venv/bin/python'),str(worker)]
            keep_available=warm_session.render(command,control,notice,cancelled,deadline)
            if not encoded.is_file() or encoded.stat().st_size<4096:
                raise RuntimeError('MiniMax produced no valid WAV; see minimax.log')
        elif stinger:_minimax_audio(req,conf,encoded,notice,cancelled,deadline,stinger=True)
        elif conf.engine=='minimax':_minimax_audio(req,conf,encoded,notice,cancelled,deadline)
        elif conf.mode=='server':_server_audio(req,conf,encoded,notice)
        elif conf.mode=='cli':_cli_audio(req,conf,encoded,notice,cancelled,deadline)
        else:raise ValueError('Unknown ACE-Step backend')
        if cancelled and cancelled(): raise RuntimeError('Audio generation canceled')
        notice('Inspecting and exporting audio with FFmpeg...')
        while True:
            _export_check(cancelled,deadline)
            try:
                extra = {'stinger': True} if stinger else {}
                result=convert_audio(encoded,output,fmt,conf.ffmpeg,conf.ffprobe,cancelled,deadline,notice,**extra)
                break
            except StingerCodecPadding:
                if not stinger or fmt == 'wav':
                    raise
                notice(f'{fmt.upper()} encoding goes past 30 seconds. Saving this same take as WAV without trimming; your export setting is unchanged.')
                fmt = 'wav'
                output = unused_audio_path(destination,title,fmt)
            except FileExistsError:
                if not automatic: raise
                output=unused_audio_path(destination,title,fmt)
                notice('Another file took the automatic name; exporting safely as '+output.name)
        if stinger:
            result['stinger'] = {'target_seconds':stinger_target, 'maximum_seconds':MAX_STINGER_SECONDS,
                                 'requested_format':requested_format}
            checks = {'instrumental_requested':True, 'musical_ending_verified':False}
            if warm_session is not None:
                result['stinger']['warm_next_take'] = keep_available
        else:
            result['duration_check']=duration_report(conf.seconds,result['duration_seconds'])
            checks=audio_preflight(song,conf)
        resolved=json.loads((Path(tmp)/'request0.json').read_text()) if conf.engine=='ace' and conf.mode=='cli' else req
        resolved_timing={k:resolved.get(k) for k in ('bpm','timesignature','duration','keyscale')}
        meta=output.with_suffix(output.suffix+'.recipe.json')
        meta.write_text(json.dumps({'song':song.title,'request':req,'format':fmt,'backend':conf.mode,'engine':conf.engine,
                                    'reviewed_lyrics':song.lyrics,'style':song.style,'preflight':checks,'resolved_timing':resolved_timing,'export':result},indent=2),encoding='utf-8')
        result['recipe']=str(meta)
        result['job_directory']=tmp
        notice(render_summary(result))
        complete = True
        return result
    finally:
        try:
            if warm_session is not None and (not complete or not keep_available or (cancelled and cancelled())):
                warm_session.close()
        finally:
            _AUD_LOCK.release()
