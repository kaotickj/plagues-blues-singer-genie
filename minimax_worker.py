"""Call official ComfyUI native nodes; preserve the decoder's float waveform."""
import json,os,sys,time,hashlib,logging
logging.basicConfig(level=logging.INFO)
from pathlib import Path
request_path=Path(sys.argv[1]).resolve()
target=Path(sys.argv[2]).resolve()
ROOT=request_path.parent
sys.argv=[sys.argv[0]]
os.environ.setdefault('OMP_NUM_THREADS','6')
COMFY=Path.home()/'.local/share/music-benchmark/ComfyUI-v0.46.0'
MODELS=Path.home()/'.local/share/models/music/minimax-music3-comfy'
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
sys.path.insert(0,str(COMFY))
import comfy.options
comfy.options.enable_args_parsing()
import torch,soundfile
import nodes,folder_paths
from comfy_extras.nodes_minimax_music import MiniMaxMusic3TextEncode,EmptyMiniMaxMusic3LatentAudio
import comfy.model_management
out=ROOT
if target.exists(): raise FileExistsError(target)
manifest=json.loads((MODELS/'source-manifest.json').read_text())
for kind in ('text_encoders','diffusion_models','vae'):
 folder_paths.add_model_folder_path(kind,str(MODELS/kind))
for record in manifest['siblings']:
 path=MODELS/record['rfilename']
 if path.is_file() and path.suffix=='.safetensors':
  assert hashlib.file_digest(path.open('rb'),'sha256').hexdigest()==record['lfs']['sha256']
request=json.loads(request_path.read_text())
start=time.monotonic();times={}
def status(message):
 p=out/'status.tmp';p.write_text(message);p.replace(out/'status.txt')
def mark(stage):
 status(stage.replace('_',' '))
 times[stage]=time.monotonic()-start
 times['gpu_peak_allocated_bytes']=torch.cuda.max_memory_allocated()
 times['gpu_peak_reserved_bytes']=torch.cuda.max_memory_reserved()
 (out/'timing.json').write_text(json.dumps(times,indent=2));print(stage,times[stage],flush=True)
status('Loading MiniMax encoder on ROCm')
with torch.inference_mode():
 clip=nodes.CLIPLoader().load_clip('minimax_music3_text_encoder_pruned_int8_convrot.safetensors',type='minimax')[0]
 mark('clip_loaded')
 status('Generating musical sequence; the model may end before the maximum duration')
 positive,seconds=MiniMaxMusic3TextEncode.execute(clip,request['caption'],request['lyrics'],request['seed'],request['max_duration'],request['cfg_scale'],request['top_k']).result
 mark('autoregression_complete')
 times['generated_conditioning_seconds']=seconds
 negative=nodes.ConditioningZeroOut().zero_out(positive)[0]
 latent=EmptyMiniMaxMusic3LatentAudio.execute(seconds,1)[0]
 model=nodes.UNETLoader().load_unet('minimax_music3_dit_int8_convrot.safetensors','default')[0]
 mark('dit_loaded')
 samples=nodes.KSampler().sample(model,request['seed'],request['steps'],request['cfg'],request['sampler'],request['scheduler'],positive,negative,latent,denoise=1.0)[0]
 mark('diffusion_complete')
 vae=nodes.VAELoader().load_vae('minimax_music3_dav.safetensors')[0]
 # Decode directly to retain raw float samples; the UI audio node applies gain scaling.
 decoded=vae.decode_tiled(samples['samples'],tile_x=1536,tile_y=1536,overlap=64).movedim(-1,1)
 audio={'waveform':decoded,'sample_rate':getattr(vae,'audio_sample_rate_output',getattr(vae,'audio_sample_rate',44100))}
 mark('decode_complete')
 waveform=audio['waveform'][0].movedim(0,1).float().cpu().numpy()
 soundfile.write(target,waveform,audio['sample_rate'],subtype='FLOAT')
 mark('wav_saved')
 comfy.model_management.unload_all_models()
print('DONE',flush=True)
