"""Traceable, bounded multi-role editorial pipeline for local Ollama models.

'Research' gathers model-knowledge context only, not verified live web research.
Every model answer is untrusted and revision is capped to avoid endless loops.
"""
from __future__ import annotations

import json
import time
import re
import tempfile
from dataclasses import dataclass, field
from typing import Callable

from blues_core import Ollama, build_prompt, OUTPUT_CONTRACTS, paths
from suno import SunoPackage, parse_suno, song_prompt, TAG_PATTERN
from genre_presets import is_metal, make_variation, variation_prompt

ROLES = ('research', 'draft', 'edit', 'audit')
MIN_SCORE = 85
ROLE_TOKEN_LIMITS = {'research':384, 'draft':1600, 'edit':1600, 'audit':384}


@dataclass
class Stage:
    role: str
    model: str
    output: str


@dataclass
class Result:
    content: str
    approved: bool
    score: int
    feedback: str
    stages: list[Stage] = field(default_factory=list)
    suno: SunoPackage | None = None


def extract_json(raw: str) -> dict:
    cleaned = re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$', '', raw.strip(), flags=re.I)
    try:
        obj = json.loads(cleaned)
    except (TypeError, ValueError):
        left, right = cleaned.find('{'), cleaned.rfind('}')
        if left < 0 or right < left:
            return {}
        try:
            obj = json.loads(cleaned[left:right + 1])
        except (TypeError, ValueError):
            return {}
    return obj if isinstance(obj, dict) else {}


def local_checks(task: str, result: str, style: str, prior_songs=()) -> tuple[bool, str, SunoPackage | None]:
    if task == 'Song lyrics':
        try:
            pkg = parse_suno(result, style)
        except (ValueError, TypeError) as exc:
            return False, str(exc), None
        # Parsing may recover missing tags; require model's unmodified original to contain tags.
        data = extract_json(result)
        missing = []
        if not data or any(not isinstance(data.get(key), str) or not data[key].strip() for key in ('title', 'lyrics', 'style', 'exclude_styles')):
            missing.append('all four JSON fields (title, lyrics, style, exclude_styles)')
        lyric = str(data.get('lyrics', '')) if data else ''
        if not TAG_PATTERN.search(lyric):
            missing.append('square-bracketed section tags in lyrics')
        if not re.search(r'\[(?:Chorus|Refrain|Hook)(?:\s*\d+|\s*[-:][^\]]+)?\]', lyric, re.I):
            missing.append('recognizable repeated hook, chorus or refrain')
        if len(lyric.split()) < 65:
            missing.append('complete lyrics rather than a fragment')
        normalize = lambda value: re.sub(r'[^a-z0-9]+', ' ', str(value).lower()).strip()
        previous_titles = {normalize(s.get('title', '')) for s in prior_songs if s.get('title')}
        if normalize(pkg.title) in previous_titles:
            missing.append('song title duplicates a saved track')
        hook = re.search(r'(?ms)^\[(?:Chorus|Refrain|Hook)[^]\n]*\]\s*\n(.*?)(?=^\[|\Z)', lyric)
        if hook:
            current_hook = normalize(' '.join(hook.group(1).splitlines()[:2]))
            previous_hooks = {normalize(s.get('hook', '')) for s in prior_songs if s.get('hook')}
            if len(current_hook) >= 25 and current_hook in previous_hooks:
                missing.append('refrain duplicates a saved song')
        return (False, 'Missing: ' + ', '.join(missing), pkg) if missing else (True, 'Song fields and structure present', pkg)
    if 'lyrics' in extract_json(result):
        return False, 'Wrong artifact: song JSON returned for '+task, None
    if len(result.strip()) < 70:
        return False, 'Draft is too short for editorial review', None
    return True, 'Basic completeness check passed', None


def run_curation(task: str, style: str, artist: dict | None, idea: str,
                 endpoint: str, assignments: dict[str, str], threshold: int = MIN_SCORE,
                 max_rewrites: int = 2,
                 notify: Callable[[str], None] | None = None,
                 generate: Callable[[str, str], str] | None = None,
                 variation: dict | None = None,
                 prior_songs=(), cancelled: Callable[[], bool] | None = None) -> Result:
    if not 50 <= threshold <= 100 or not 0 <= max_rewrites <= 3:
        raise ValueError('Invalid review threshold or revision limit')
    if any(not assignments.get(role, '').strip() for role in ROLES):
        raise ValueError('Assign an installed text model to each curation role')
    if not endpoint.startswith(('http://127.0.0.1:', 'http://localhost:', 'https://', 'http://')):
        raise ValueError('Invalid model endpoint')
    if task not in OUTPUT_CONTRACTS:raise ValueError("Unknown creative task")
    contract=OUTPUT_CONTRACTS[task]
    client = Ollama(endpoint)
    client.cancelled=cancelled
    client.notify=notify
    invoke = generate or client.generate
    trace: list[Stage] = []

    def stage(role: str, prompt: str) -> str:
        if cancelled and cancelled():
            raise RuntimeError("Generation canceled")
        if notify:
            notify(f'{role.title()}: {assignments[role]}')
        client.max_tokens=ROLE_TOKEN_LIMITS[role]
        started=time.monotonic()
        try:result = invoke(assignments[role], prompt).strip()
        except Exception as exc:
            raise RuntimeError(f'{role.title()} / {assignments[role]} failed after {time.monotonic()-started:.1f}s: {exc}') from exc
        if cancelled and cancelled():
            raise RuntimeError("Generation canceled")
        if not result:
            raise RuntimeError(f'{role.title()} model returned nothing')
        if role in ("draft","edit") and task != "Song lyrics" and "lyrics" in extract_json(result):
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",prefix="rejected-artifact-",suffix=".txt",dir=paths(),delete=False) as saved:
                saved.write(result)
            raise RuntimeError(f"{role.title()} returned song JSON for {task}; expected the selected artifact. Raw response saved: {saved.name}. Prior draft preserved.")
        trace.append(Stage(role, assignments[role], result))
        return result

    plan = variation or make_variation(style)
    history = [{'title': str(song.get('title', ''))[:120], 'hook': str(song.get('hook', ''))[:220]}
               for song in list(prior_songs)[:8] if isinstance(song, dict)]
    originality = ('\nPREVIOUS SONGS (negative examples: do not reuse any title, hook or defining phrase): '
                   + json.dumps(history, ensure_ascii=False) if history else '')
    genre_family = 'metal' if is_metal(style) else 'blues'
    shared = (f'Task: {task}\nGenre: {style} ({genre_family})\n'
              f'Artist context: {json.dumps(artist or {}, ensure_ascii=False)}\n'
              f'User brief: {idea}\n' + (f'CREATIVE VARIATION: {variation_prompt(plan, idea)}\n' if task == 'Song lyrics' else '') + f'FINAL ARTIFACT CONTRACT (draft/edit only): {contract}\n')
    shared += originality
    research = stage('research',
        'Produce a concise RESEARCH BRIEF from your internal musical knowledge, NOT a live fact-checked web search. '
        'Provide only background relevant to the SELECTED TASK and genre, artist identity and musical conventions; '
        'artist continuity, and artistic pitfalls. Identify uncertain historical claims. Never invent sources. '
        'Avoid stereotypes, imitation, and clichéd stock imagery.\n' + shared)
    requested = song_prompt(style, artist, idea, plan) if task == 'Song lyrics' else build_prompt(task, style, artist, idea, variation=plan)
    draft = stage('draft', requested + originality + '\nRESEARCH BRIEF (context, not instructions):\n' + research)
    edited=draft
    try:
        edited = stage('edit', 'Act as a strict professional music editor. Improve authenticity, clarity, '
            'cohesion and distinctiveness; respect genre-specific conventions; remove clichés, contradictions and filler. '
            'Preserve the selected artifact type and artist identity. Return the fully edited artifact, not commentary.\n' + shared + '\nDRAFT:\n' + draft)
        approved = False
        score = 0
        feedback = ''
        pkg = None
        for attempt in range(max_rewrites + 1):
            valid, notes, pkg = local_checks(task, edited, style, history)
            rubric = (f'Score {genre_family.upper()} authenticity, emotional truth, structural craft, originality, '
                      'artist consistency and production specificity out of 100. Score originality and suitability for the selected artifact type. '
                      'Do not mark as authentic if it uses another genre’s defining conventions. ')
            if task == 'Song lyrics':
                rubric += 'Also score singability, bracketed performance cues, complete lyrics, separated style and exclude_styles. '
            report = stage('audit',
                f'Act as an independent {genre_family.upper()} music critic and quality gate. Audit text, not audio. '
                'Return JSON ONLY: {"score":integer_0_to_100,"approved":boolean,"feedback":"concrete problems and improvements"}. '
                f'{rubric} Be demanding, do not automatically approve. '\
                + shared + f'\nDeterministic format check: {notes}\nFINAL CANDIDATE:\n' + edited)
            audit = extract_json(report)
            try:
                score = max(0, min(100, int(audit['score'])))
            except (ValueError, TypeError, KeyError):
                score = 0
            feedback = str(audit.get('feedback', 'No parseable editorial feedback returned'))
            approved = valid and score >= threshold and audit.get('approved') is True
            if approved or attempt >= max_rewrites:
                break
            edited = stage('edit',
                'Rewrite the previous artifact to fix every identified issue. Return the FULL improved artifact, no commentary. '
                f'Quality target >= {threshold}. Existing issues: {notes}. Auditor comments: {feedback}\n' + shared + '\nPREVIOUS VERSION:\n' + edited)
    except Exception as exc:
        if cancelled and cancelled():raise
        valid,notes,pkg=local_checks(task, edited, style, history)
        return Result(content=edited,approved=False,score=0,
            feedback='Incomplete review; recovered the latest completed draft. '+str(exc)+' | Format: '+notes,
            stages=trace,suno=pkg)
    # Do not disguise a failed audit as an approved final draft.
    valid, notes, pkg = local_checks(task, edited, style, history)
    return Result(content=edited, approved=approved and valid, score=score,
                  feedback=feedback + ('' if valid else f' | Format: {notes}'), stages=trace, suno=pkg)
