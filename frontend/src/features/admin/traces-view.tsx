"use client";

import { useState } from "react";
import type { AgentStepRecord, AgentTrace } from "@/types/api";
import { Pip } from "./charts";
import { useI18n } from "@/lib/i18n";
import { useLabels } from "./labels";
import styles from "./admin.module.css";

/** Long hits start collapsed to three lines; the full chunk is one click away. */
const COLLAPSE_AFTER_CHARS = 180;

function KnowledgeHit({ source, score, content }: { source: string; score: number; content: string }) {
  const tr = useI18n().admin.traces;
  const [open, setOpen] = useState(false);
  const long = content.length > COLLAPSE_AFTER_CHARS;
  return (
    <li>
      <span className={styles.hitHead}>
        <strong>{source}</strong>
        <span className="mono">{score.toFixed(3)}</span>
      </span>
      <p data-open={open || !long || undefined}>{content}</p>
      {long ? (
        <button type="button" className={styles.hitToggle} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          {open ? tr.showLess : tr.showMore(content.length)}
        </button>
      ) : null}
    </li>
  );
}

interface TracesViewProps {
  traces: AgentTrace[] | null;
  error: string;
}

const agentTone: Record<string, string> = {
  coordinator: "var(--ink)",
  understanding: "var(--sky)",
  safety: "var(--ember)",
  context: "var(--plum)",
  response: "var(--accent)",
};

function toneFor(agent = ""): string {
  const key = Object.keys(agentTone).find((name) => agent.toLowerCase().includes(name));
  return key ? agentTone[key] : "var(--ochre)";
}

function stepLines(steps: AgentStepRecord[]) {
  const core = steps.filter((step) => !step.kind);
  const events = steps.filter((step) => step.kind === "agent_event");
  const tasks = steps.filter((step) => step.kind === "agent_task");
  const artifacts = steps.filter((step) => step.kind === "agent_artifact");
  return { core, events, tasks, artifacts };
}

function TraceDetail({ trace }: { trace: AgentTrace }) {
  const tr = useI18n().admin.traces;
  const L = useLabels();
  const { core, events, tasks, artifacts } = stepLines(trace.agentSteps);
  const redacted = trace.originalInput !== trace.sanitizedInput;

  return (
    <article className={styles.traceDetail}>
      <header className={styles.traceHeader}>
        <div>
          <p className="mono">Trace #{trace.id} · {L.shortTime(trace.createdAt)}</p>
          <h2>{tr.title(trace.username || null)}</h2>
        </div>
        <div className={styles.traceTags}>
          <Pip def={L.risk(trace.riskLevel)} />
          <span className={styles.softTag}>{L.intent(trace.intent).label}</span>
        </div>
      </header>

      <section className={styles.traceBlock}>
        <h3>{tr.input}{redacted ? <span className={styles.redactNote}>{tr.redacted}</span> : null}</h3>
        <blockquote className={styles.quote}>{trace.sanitizedInput || trace.originalInput}</blockquote>
        {trace.memoryBrief ? <p className={styles.memory}><span className="mono">memory</span>{trace.memoryBrief}</p> : null}
      </section>

      <section className={styles.traceBlock}>
        <h3>{tr.collaboration} <span className="mono">{tr.steps(core.length)}</span></h3>
        <ol className={styles.timeline}>
          {core.map((step, index) => (
            <li key={`${step.step}-${index}`} style={{ ["--agent" as string]: toneFor(step.agent) }}>
              <span className={styles.timelineAgent}>{step.agent}</span>
              <div>
                <strong className="mono">{step.action}</strong>
                {step.observation ? <p>{step.observation}</p> : null}
              </div>
            </li>
          ))}
        </ol>
        {events.length || tasks.length || artifacts.length ? (
          <p className={`${styles.traceMeta} mono`}>
            {tr.meta(events.length, tasks.length, artifacts.length)}
          </p>
        ) : null}
      </section>

      {trace.retrievedKnowledge.length ? (
        <section className={styles.traceBlock}>
          <h3>{tr.knowledge} <span className="mono">{trace.retrievedKnowledge.length}</span></h3>
          <ul className={styles.knowledgeHits}>
            {trace.retrievedKnowledge.map((hit, index) => (
              <KnowledgeHit key={`${hit.source}-${index}`} source={hit.source} score={hit.score} content={hit.content} />
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  );
}

export function TracesView({ traces, error }: TracesViewProps) {
  const tr = useI18n().admin.traces;
  const L = useLabels();
  const [selected, setSelected] = useState<number | null>(null);

  if (error) return <p className={styles.quiet}>{tr.error(error)}</p>;
  if (!traces) return <p className={styles.quiet}>{tr.loading}</p>;
  if (!traces.length) return <p className={styles.quiet}>{tr.none}</p>;

  const active = traces.find((trace) => trace.id === selected) ?? traces[0];

  return (
    <div className={styles.split2}>
      <ul className={styles.traceList}>
        {traces.map((trace) => (
          <li key={trace.id}>
            <button type="button" data-active={trace.id === active.id || undefined} data-risk={trace.riskLevel} onClick={() => setSelected(trace.id)}>
              <span className={styles.traceListTop}>
                <strong>{trace.username || tr.anonymous}</strong>
                <small className="mono">{L.shortTime(trace.createdAt)}</small>
              </span>
              <span className={styles.traceListText}>{trace.sanitizedInput || trace.originalInput}</span>
            </button>
          </li>
        ))}
      </ul>
      <TraceDetail trace={active} />
    </div>
  );
}
