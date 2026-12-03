"""Orchestrator: Analyst -> (Adapter <-> Critic loop) per profile, in parallel."""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .agents import Adapter, Analyst, Critic
from .llm import LLMClient
from .models import (LearnerProfile, LessonAnalysis, LessonInput, PipelineResult, ProfileResult,
                     TraceEvent)
from .profiles import get_profiles


class Pipeline:
    def __init__(self, llm: LLMClient | None = None, max_rounds: int = 2, max_workers: int | None = None,
                 on_event: Callable[[TraceEvent], None] | None = None):
        self.llm = llm
        self.analyst, self.adapter, self.critic = Analyst(llm), Adapter(llm), Critic(llm)
        self.max_rounds = max(1, max_rounds)
        self.max_workers = max_workers or int(os.getenv("ADAPTA_MAX_WORKERS", "4"))
        self._trace: list[TraceEvent] = []
        self._lock = threading.Lock()
        self._on_event = on_event

    def _emit(self, ev: TraceEvent) -> None:
        with self._lock:
            self._trace.append(ev)
        if self._on_event:
            try:
                self._on_event(ev)
            except Exception:  # UI callbacks must never break the pipeline
                pass

    def _run_profile(self, lesson: LessonInput, analysis: LessonAnalysis, profile: LearnerProfile) -> ProfileResult:
        adaptation = self.adapter.run(lesson, analysis, profile, self._emit)
        report = self.critic.run(lesson, analysis, profile, adaptation, self._emit)
        rounds = 1
        best = (report.score, adaptation, report)
        while not report.passed and rounds < self.max_rounds:
            rounds += 1
            adaptation = self.adapter.run(lesson, analysis, profile, self._emit, feedback=report.issues)
            report = self.critic.run(lesson, analysis, profile, adaptation, self._emit)
            if report.score >= best[0]:
                best = (report.score, adaptation, report)
        _, adaptation, report = best  # never return a worse revision than an earlier one
        return ProfileResult(profile=profile, adaptation=adaptation, critic=report, rounds=rounds)

    def run(self, lesson: LessonInput, profile_ids: list[str] | None = None) -> PipelineResult:
        t0 = time.perf_counter()
        self._trace = []
        profiles = get_profiles(profile_ids)
        analysis = self.analyst.run(lesson, self._emit)
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futures = [pool.submit(self._run_profile, lesson, analysis, p) for p in profiles]
            results = []
            for p, f in zip(profiles, futures):
                try:
                    results.append(f.result())
                except Exception as exc:  # isolate failures per profile
                    self._emit(TraceEvent(step="profile", agent="Orchestrator", profile_id=p.id, status="error",
                                          detail=str(exc)[:200]))
        return PipelineResult(lesson=lesson, analysis=analysis, results=results, trace=list(self._trace),
                              provider=self.llm.name if self.llm else "offline (rule-based)",
                              total_ms=int((time.perf_counter() - t0) * 1000))
