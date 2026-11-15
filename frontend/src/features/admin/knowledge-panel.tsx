"use client";

import { useState } from "react";
import { CloudUploadOutlined, SaveOutlined, SyncOutlined } from "@ant-design/icons";
import { Button, Upload, type UploadFile } from "antd";
import { apiJson } from "@/lib/api";
import { useI18n, type Messages } from "@/lib/i18n";
import type { KnowledgeIngestResult, KnowledgeStatus } from "@/types/api";
import styles from "./admin.module.css";

interface KnowledgePanelProps {
  status: KnowledgeStatus | null;
  statusError?: string;
  onRefresh: () => Promise<void>;
}

type Feedback = { text: string; tone: "idle" | "ok" | "error" };
/** Feedback is kept as a render function, so it follows a language switch mid-task. */
type FeedbackFn = (k: Messages["admin"]["knowledge"]) => Feedback;

export function KnowledgePanel({ status, statusError, onRefresh }: KnowledgePanelProps) {
  const [files, setFiles] = useState<UploadFile[]>([]);
  const t = useI18n();
  const k = t.admin.knowledge;
  const [feedback, setFeedbackFn] = useState<FeedbackFn>(() => (m: Messages["admin"]["knowledge"]) => ({ text: m.intro, tone: "idle" as const }));
  const say = (fn: FeedbackFn) => setFeedbackFn(() => fn);
  const reason = (error: unknown) => (error instanceof Error ? error.message : t.common.unknownError);
  const [busy, setBusy] = useState<"upload" | "rebuild" | "backup" | null>(null);

  async function upload() {
    const file = files[0]?.originFileObj;
    if (!file) return say((m) => ({ text: m.chooseFile, tone: "error" }));
    setBusy("upload");
    say((m) => ({ text: m.parsing, tone: "idle" }));
    const body = new FormData();
    body.append("file", file);
    try {
      const result = await apiJson<KnowledgeIngestResult>("/api/admin/knowledge/file", { method: "POST", body });
      say((m) => ({ text: m.added(result.source, result.chunks), tone: "ok" }));
      setFiles([]);
      await onRefresh();
    } catch (error) {
      const detail = reason(error);
      say((m) => ({ text: m.uploadFailed(detail), tone: "error" }));
    } finally {
      setBusy(null);
    }
  }

  async function runAction(kind: "rebuild" | "backup") {
    setBusy(kind);
    say((m) => ({ text: kind === "backup" ? m.backingUp : m.rebuilding, tone: "idle" }));
    try {
      if (kind === "backup") {
        const result = await apiJson<{ snapshot: string }>("/api/admin/knowledge/backup", { method: "POST" });
        say((m) => ({ text: m.backedUp(result.snapshot), tone: "ok" }));
      } else {
        const result = await apiJson<{ indexedChunks: number }>("/api/admin/knowledge/rebuild-vector", { method: "POST" });
        say((m) => ({ text: m.rebuilt(result.indexedChunks), tone: "ok" }));
      }
      await onRefresh();
    } catch (error) {
      const detail = reason(error);
      say((m) => ({ text: m.failed(detail), tone: "error" }));
    } finally {
      setBusy(null);
    }
  }

  const current = feedback(k);

  const figures = [
    { label: k.stored, value: statusError ? "—" : status?.databaseChunks ?? "…" },
    { label: k.vector, value: status?.vectorAvailable ? status.vectorChunks ?? 0 : "—" },
    { label: k.vectorSearch, value: statusError ? k.unknown : status ? (status.vectorAvailable ? k.on : k.off) : "…" },
    {
      label: k.byLanguage,
      value: status?.languageChunks ? `${status.languageChunks.zh} / ${status.languageChunks.en}` : statusError ? "—" : "…",
    },
  ];

  return (
    <div className={styles.knowledge}>
      <dl className={styles.figures}>
        {figures.map((figure) => (
          <div key={figure.label}>
            <dt>{figure.label}</dt>
            <dd>{figure.value}</dd>
          </div>
        ))}
      </dl>
      {statusError ? <p className={styles.errorLine}>{k.statusFailed(statusError)}</p> : null}

      <Upload.Dragger
        className={styles.dropzone}
        accept=".pdf,.md,.markdown,.txt,application/pdf,text/markdown,text/plain"
        beforeUpload={() => false}
        fileList={files}
        maxCount={1}
        onChange={({ fileList }) => setFiles(fileList)}
      >
        <CloudUploadOutlined className={styles.dropIcon} />
        <p className={styles.dropTitle}>{k.dropTitle}</p>
        <p className={styles.dropNote}>{k.dropNote}</p>
      </Upload.Dragger>

      <div className={styles.actions}>
        <Button type="primary" icon={<SaveOutlined />} loading={busy === "upload"} disabled={busy !== null || !files.length} onClick={() => void upload()}>
          {k.upload}
        </Button>
        <Button icon={<SyncOutlined spin={busy === "rebuild"} />} disabled={busy !== null} onClick={() => void runAction("rebuild")}>
          {k.rebuild}
        </Button>
        <Button loading={busy === "backup"} disabled={busy !== null} onClick={() => void runAction("backup")}>
          {k.backup}
        </Button>
      </div>
      <p className={styles.feedback} data-tone={current.tone} aria-live="polite">{current.text}</p>
    </div>
  );
}
