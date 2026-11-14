"use client";

import { useState } from "react";
import { CloudUploadOutlined, SaveOutlined, SyncOutlined } from "@ant-design/icons";
import { Button, Upload, type UploadFile } from "antd";
import { apiJson } from "@/lib/api";
import type { KnowledgeIngestResult, KnowledgeStatus } from "@/types/api";
import styles from "./admin.module.css";

interface KnowledgePanelProps {
  status: KnowledgeStatus | null;
  statusError?: string;
  onRefresh: () => Promise<void>;
}

type Feedback = { text: string; tone: "idle" | "ok" | "error" };

export function KnowledgePanel({ status, statusError, onRefresh }: KnowledgePanelProps) {
  const [files, setFiles] = useState<UploadFile[]>([]);
  const [feedback, setFeedback] = useState<Feedback>({ text: "支持 PDF、Markdown、TXT，上传后自动切分并进入混合检索。", tone: "idle" });
  const [busy, setBusy] = useState<"upload" | "rebuild" | "backup" | null>(null);

  async function upload() {
    const file = files[0]?.originFileObj;
    if (!file) return setFeedback({ text: "请先选择一个文件。", tone: "error" });
    setBusy("upload");
    setFeedback({ text: "正在解析、切分并写入知识库…", tone: "idle" });
    const body = new FormData();
    body.append("file", file);
    try {
      const result = await apiJson<KnowledgeIngestResult>("/api/admin/knowledge/file", { method: "POST", body });
      setFeedback({ text: `「${result.source}」已入库 ${result.chunks} 个片段。`, tone: "ok" });
      setFiles([]);
      await onRefresh();
    } catch (error) {
      setFeedback({ text: `上传失败：${error instanceof Error ? error.message : "未知错误"}`, tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  async function runAction(kind: "rebuild" | "backup") {
    setBusy(kind);
    setFeedback({ text: kind === "backup" ? "正在备份向量索引…" : "正在重建向量索引…", tone: "idle" });
    try {
      if (kind === "backup") {
        const result = await apiJson<{ snapshot: string }>("/api/admin/knowledge/backup", { method: "POST" });
        setFeedback({ text: `备份完成：${result.snapshot}`, tone: "ok" });
      } else {
        const result = await apiJson<{ indexedChunks: number }>("/api/admin/knowledge/rebuild-vector", { method: "POST" });
        setFeedback({ text: `重建完成，共索引 ${result.indexedChunks} 个片段。`, tone: "ok" });
      }
      await onRefresh();
    } catch (error) {
      setFeedback({ text: `操作失败：${error instanceof Error ? error.message : "未知错误"}`, tone: "error" });
    } finally {
      setBusy(null);
    }
  }

  const figures = [
    { label: "数据库片段", value: statusError ? "—" : status?.databaseChunks ?? "…" },
    { label: "向量片段", value: status?.vectorAvailable ? status.vectorChunks ?? 0 : "—" },
    { label: "向量检索", value: statusError ? "未知" : status ? (status.vectorAvailable ? "可用" : "不可用") : "…" },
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
      {statusError ? <p className={styles.errorLine}>状态读取失败：{statusError}</p> : null}

      <Upload.Dragger
        className={styles.dropzone}
        accept=".pdf,.md,.markdown,.txt,application/pdf,text/markdown,text/plain"
        beforeUpload={() => false}
        fileList={files}
        maxCount={1}
        onChange={({ fileList }) => setFiles(fileList)}
      >
        <CloudUploadOutlined className={styles.dropIcon} />
        <p className={styles.dropTitle}>把资料拖到这里</p>
        <p className={styles.dropNote}>或点击选择 · 一次一个文件 · 心理健康手册、校内资源、危机流程等</p>
      </Upload.Dragger>

      <div className={styles.actions}>
        <Button type="primary" icon={<SaveOutlined />} loading={busy === "upload"} disabled={busy !== null || !files.length} onClick={() => void upload()}>
          上传入库
        </Button>
        <Button icon={<SyncOutlined spin={busy === "rebuild"} />} disabled={busy !== null} onClick={() => void runAction("rebuild")}>
          重建向量索引
        </Button>
        <Button loading={busy === "backup"} disabled={busy !== null} onClick={() => void runAction("backup")}>
          备份索引
        </Button>
      </div>
      <p className={styles.feedback} data-tone={feedback.tone} aria-live="polite">{feedback.text}</p>
    </div>
  );
}
