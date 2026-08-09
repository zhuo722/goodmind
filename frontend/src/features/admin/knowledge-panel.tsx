"use client";

import { useState } from "react";
import { CloudServerOutlined, InboxOutlined, SaveOutlined, SyncOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Space, Tag, Typography, Upload, type UploadFile } from "antd";
import { apiJson } from "@/lib/api";
import type { KnowledgeIngestResult, KnowledgeStatus } from "@/types/api";

interface KnowledgePanelProps {
  status: KnowledgeStatus | null;
  statusError?: string;
  onRefresh: () => Promise<void>;
}

export function KnowledgePanel({ status, statusError, onRefresh }: KnowledgePanelProps) {
  const [files, setFiles] = useState<UploadFile[]>([]);
  const [feedback, setFeedback] = useState<{ text: string; type: "info" | "success" | "error" }>({ text: "支持 PDF、Markdown 和 TXT，上传后自动切分入库。", type: "info" });
  const [busy, setBusy] = useState<"upload" | "rebuild" | "backup" | null>(null);
  const statusText = statusError
    ? "状态读取失败"
    : status
      ? `数据库 ${status.databaseChunks} 片段`
      : "正在读取";

  async function upload() {
    const file = files[0]?.originFileObj;
    if (!file) {
      setFeedback({ text: "请先选择一个知识库文件", type: "error" });
      return;
    }
    setBusy("upload");
    setFeedback({ text: "正在解析、切分并写入知识库…", type: "info" });
    const data = new FormData();
    data.append("file", file);
    try {
      const result = await apiJson<KnowledgeIngestResult>("/api/admin/knowledge/file", { method: "POST", body: data });
      setFeedback({ text: `${result.source} 已入库 ${result.chunks} 个片段`, type: "success" });
      setFiles([]);
      await onRefresh();
    } catch (error) {
      setFeedback({ text: `上传失败：${error instanceof Error ? error.message : "未知错误"}`, type: "error" });
    } finally {
      setBusy(null);
    }
  }

  async function runAction(kind: "rebuild" | "backup") {
    setBusy(kind);
    setFeedback({ text: kind === "backup" ? "正在备份向量索引…" : "正在重建向量索引…", type: "info" });
    try {
      if (kind === "backup") {
        const result = await apiJson<{ snapshot: string }>("/api/admin/knowledge/backup", { method: "POST" });
        setFeedback({ text: `备份完成：${result.snapshot}`, type: "success" });
      } else {
        const result = await apiJson<{ indexedChunks: number }>("/api/admin/knowledge/rebuild-vector", { method: "POST" });
        setFeedback({ text: `重建完成：${result.indexedChunks} 个片段`, type: "success" });
      }
      await onRefresh();
    } catch (error) {
      setFeedback({ text: `操作失败：${error instanceof Error ? error.message : "未知错误"}`, type: "error" });
    } finally {
      setBusy(null);
    }
  }

  return <Card className="knowledge-card" variant="borderless" title={<div><span className="section-kicker">KNOWLEDGE BASE</span><strong>RAG 知识库</strong></div>} extra={<Space><Tag icon={<CloudServerOutlined />} color={statusError ? "error" : "success"}>{statusText}</Tag>{status?.vectorAvailable ? <Tag color="processing">向量 {status.vectorChunks ?? 0}</Tag> : <Tag>向量不可用</Tag>}</Space>}>
    <Upload.Dragger
      accept=".pdf,.md,.markdown,.txt,application/pdf,text/markdown,text/plain"
      beforeUpload={() => false}
      fileList={files}
      maxCount={1}
      onChange={({ fileList }) => setFiles(fileList)}
    >
      <InboxOutlined className="upload-icon" />
      <Typography.Text strong>点击或拖拽知识文件到这里</Typography.Text>
      <Typography.Text type="secondary">单次上传一个文件，内容会自动进入混合检索库</Typography.Text>
    </Upload.Dragger>
    <Space className="knowledge-actions" wrap>
      <Button type="primary" icon={<SaveOutlined />} loading={busy === "upload"} disabled={busy !== null || !files.length} onClick={() => void upload()}>上传入库</Button>
      <Button icon={<SyncOutlined spin={busy === "rebuild"} />} disabled={busy !== null} onClick={() => void runAction("rebuild")}>重建索引</Button>
      <Button icon={<CloudServerOutlined />} loading={busy === "backup"} disabled={busy !== null} onClick={() => void runAction("backup")}>备份索引</Button>
    </Space>
    <Alert className="knowledge-feedback" showIcon type={feedback.type} title={feedback.text} />
  </Card>;
}
