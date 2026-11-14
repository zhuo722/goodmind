"use client";

import { useState } from "react";
import type { AgentStepRecord, AgentTrace } from "@/types/api";
import { Pip } from "./charts";
import { intent, risk, shortTime } from "./labels";
import styles from "./admin.module.css";

interface TracesViewProps {
  traces: AgentTrace[] | null;
  error: string;
}

const agentTone: Record<string, string> = {
  coordinator: "var(--ink)",
  understanding: "var(--sky)",
  safety: "var(--ember)",
  context: "var(--plum)",
  response: "var(--forest)",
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
  const { core, events, tasks, artifacts } = stepLines(trace.agentSteps);
  const redacted = trace.originalInput !== trace.sanitizedInput;

  return (
    <article className={styles.traceDetail}>
      <header className={styles.traceHeader}>
        <div>
          <p className="mono">Trace #{trace.id} · {shortTime(trace.createdAt)}</p>
          <h2>{trace.username || "匿名"} 的一次对话</h2>
        </div>
        <div className={styles.traceTags}>
          <Pip def={risk(trace.riskLevel)} />
          <span className={styles.softTag}>{intent(trace.intent).label}</span>
        </div>
      </header>

      <section className={styles.traceBlock}>
        <h3>输入{redacted ? <span className={styles.redactNote}>已脱敏</span> : null}</h3>
        <blockquote className={styles.quote}>{trace.sanitizedInput || trace.originalInput}</blockquote>
        {trace.memoryBrief ? <p className={styles.memory}><span className="mono">memory</span>{trace.memoryBrief}</p> : null}
      </section>

      <section className={styles.traceBlock}>
        <h3>Agent 协作 <span className="mono">{core.length} 步</span></h3>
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
            {events.length} 个事件 · {tasks.length} 个任务 · {artifacts.length} 个产物
          </p>
        ) : null}
      </section>

      {trace.retrievedKnowledge.length ? (
        <section className={styles.traceBlock}>
          <h3>检索到的知识 <span className="mono">{trace.retrievedKnowledge.length}</span></h3>
          <ul className={styles.knowledgeHits}>
            {trace.retrievedKnowledge.map((hit, index) => (
              <li key={`${hit.source}-${index}`}>
                <span className={styles.hitHead}>
                  <strong>{hit.source}</strong>
                  <span className="mono">{hit.score.toFixed(3)}</span>
                </span>
                <p>{hit.content}</p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  );
}

export function TracesView({ traces, error }: TracesViewProps) {
  const [selected, setSelected] = useState<number | null>(null);

  if (error) return <p className={styles.quiet}>无法读取 Agent 轨迹：{error}</p>;
  if (!traces) return <p className={styles.quiet}>正在读取 Agent 轨迹…</p>;
  if (!traces.length) return <p className={styles.quiet}>还没有 Agent 运行记录。</p>;

  const active = traces.find((trace) => trace.id === selected) ?? traces[0];

  return (
    <div className={styles.split2}>
      <ul className={styles.traceList}>
        {traces.map((trace) => (
          <li key={trace.id}>
            <button type="button" data-active={trace.id === active.id || undefined} data-risk={trace.riskLevel} onClick={() => setSelected(trace.id)}>
              <span className={styles.traceListTop}>
                <strong>{trace.username || "匿名"}</strong>
                <small className="mono">{shortTime(trace.createdAt)}</small>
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
