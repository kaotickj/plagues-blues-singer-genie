"""Advisory checks; these do not alter lyrics, captions or audio."""
import math,re

def lyric_density(lyrics,seconds):
    sung=re.sub(r'\[[^\]]*\]',' ',lyrics,flags=re.S)
    words=len(re.findall(r"\w+(?:['’\-]\w+)*",sung))
    rate=words*60/seconds if seconds>0 else 0
    return dict(sung_words=words,requested_seconds=seconds,words_per_minute=round(rate,1),
                warning=bool(words and rate>180),heuristic='Advisory threshold >180 written words/minute; not a singing-speed limit or quality prediction. Bracketed directions excluded; repeats and syllable lengths are not estimated.')

def caption_timing(style):
    values=re.findall(r'\b(\d{2,3})\s*BPM\b',style,re.I)+re.findall(r'\bBPM\s*[:=]?\s*~?\s*(\d{2,3})\b',style,re.I)
    for low,high in re.findall(r'\b(\d{2,3})\s*[-–]\s*(\d{2,3})\s*BPM\b',style,re.I):values.extend([low,high])
    return dict(bpms=sorted(set(map(int,values))),
                meters=sorted(set(re.findall(r'\b(\d{1,2})\s*/\s*(2|4|8|16)\b',style))))

def preflight(lyrics,style,seconds,bpm,meter):
    density=lyric_density(lyrics,seconds);timing=caption_timing(style);warnings=[]
    if density['warning']:
        warnings.append(f"About {density['sung_words']} sung words in {seconds}s ({density['words_per_minute']:.0f} words/minute). This may crowd the singing and instrumental gaps. This is a rough warning, not a universal singing limit; bracketed directions are excluded.")
    if timing['bpms'] and timing['bpms']!=[bpm]:warnings.append(f"Style says BPM {', '.join(map(str,timing['bpms']))}; the numeric control sends {bpm}. Resolve the difference or explicitly proceed unchanged.")
    for numerator,denominator in timing['meters']:
        if meter and (numerator!=meter or denominator!='4'):
            warnings.append(f"Style says {numerator}/{denominator}; the runner receives numerator {meter}, with no denominator field. This does not encode the same notation explicitly. Compound feel may coexist with a beat grouping, but this runner does not guarantee that interpretation. Use Auto from Style or choose a numerator deliberately.")
    return dict(density=density,caption_timing=timing,requested_timing=dict(bpm=bpm,timesignature=meter,duration=seconds),warnings=warnings)

def duration_report(requested,actual):
    if not math.isfinite(actual) or actual<=0:raise ValueError('Output duration must be positive and finite')
    shortfall=max(0,requested-actual)
    threshold=max(2.0,requested*.10)
    return dict(requested_seconds=requested,actual_seconds=actual,shortfall_seconds=round(shortfall,3),
                warning=shortfall>threshold,warning_threshold_seconds=threshold,
                meaning='Measured length only; does not verify that all lyrics or sections were performed.')

def render_summary(result):
    stinger=result.get('stinger')
    if stinger:
        target=stinger['target_seconds']
        goal=f"up to {stinger['maximum_seconds']}s" if target==stinger['maximum_seconds'] else f"about {target}s"
        requested = stinger.get('requested_format')
        fmt = result.get('format')
        fallback = f" Saved as {fmt.upper()} because {requested.upper()} encoding exceeded the cap." if requested and fmt and requested != fmt else ''
        return f"Stinger saved: {result['duration_seconds']:.2f}s (goal {goal}).{fallback} {result['path']}"
    duration=result.get('duration_check')
    if not duration:return 'Audio saved: '+str(result.get('path','(see audio log)'))
    prefix='Partial audio saved — duration shortfall' if duration['warning'] else 'Audio saved'
    return f"{prefix}: requested {duration['requested_seconds']:g}s, produced {duration['actual_seconds']:.2f}s. {result['path']}"
