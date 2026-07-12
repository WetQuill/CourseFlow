"use client";

import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Document, Page, pdfjs } from "react-pdf";

import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

import {
  Material,
  getMaterialContentUrl,
  getMaterialExtension,
  getMaterialPreviewUrl
} from "@/lib/api";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

type MaterialReaderProps = {
  material: Material;
};

function ReaderMessage({ children }: { children: React.ReactNode }) {
  return (
    <div className="readerMessage" role="status">
      <span aria-hidden="true">CF</span>
      <p>{children}</p>
    </div>
  );
}

function PdfReader({ material }: MaterialReaderProps) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const [pageCount, setPageCount] = useState(0);
  const [pageNumber, setPageNumber] = useState(1);
  const [viewportWidth, setViewportWidth] = useState(900);
  const [zoom, setZoom] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    setPageCount(0);
    setPageNumber(1);
    setZoom(1);
    setError("");
  }, [material.id]);

  useEffect(() => {
    const viewport = viewportRef.current;
    if (!viewport) {
      return;
    }
    const observer = new ResizeObserver(([entry]) => setViewportWidth(entry.contentRect.width));
    observer.observe(viewport);
    return () => observer.disconnect();
  }, []);

  const extension = getMaterialExtension(material);
  const fileUrl = ["ppt", "pptx"].includes(extension)
    ? getMaterialPreviewUrl(material.course_id, material.id)
    : getMaterialContentUrl(material.course_id, material.id);
  const fittedWidth = Math.max(280, Math.min(1040, viewportWidth - 44)) * zoom;

  function movePage(offset: number) {
    setPageNumber((current) => Math.min(pageCount, Math.max(1, current + offset)));
  }

  return (
    <div className="pdfReader">
      <div className="readerToolbar" aria-label="PDF 阅读工具栏">
        <div className="readerPageControls">
          <button disabled={pageNumber <= 1} onClick={() => movePage(-1)} type="button">
            ← 上一页
          </button>
          <label>
            <span>页码</span>
            <input
              aria-label="当前页码"
              disabled={!pageCount}
              max={pageCount || 1}
              min={1}
              onChange={(event) => {
                const nextPage = Number(event.target.value);
                if (Number.isFinite(nextPage)) {
                  setPageNumber(Math.min(pageCount || 1, Math.max(1, nextPage)));
                }
              }}
              type="number"
              value={pageNumber}
            />
            <b>/ {pageCount || "—"}</b>
          </label>
          <button disabled={!pageCount || pageNumber >= pageCount} onClick={() => movePage(1)} type="button">
            下一页 →
          </button>
        </div>
        <div className="readerZoomControls">
          <button aria-label="缩小" disabled={zoom <= 0.65} onClick={() => setZoom((value) => Math.max(0.65, value - 0.15))} type="button">
            −
          </button>
          <output>{Math.round(zoom * 100)}%</output>
          <button aria-label="放大" disabled={zoom >= 1.9} onClick={() => setZoom((value) => Math.min(1.9, value + 0.15))} type="button">
            +
          </button>
        </div>
      </div>
      <div className="pdfCanvasViewport" ref={viewportRef}>
        {error ? (
          <ReaderMessage>
            {extension.startsWith("ppt")
              ? "课件预览生成失败，请确认服务器已安装 LibreOffice，或先下载原件查看。"
              : "PDF 读取失败，请下载原件后重试。"}
          </ReaderMessage>
        ) : (
          <Document
            error=""
            file={fileUrl}
            loading={<ReaderMessage>{extension.startsWith("ppt") ? "正在生成课件预览…" : "正在编排 PDF 页面…"}</ReaderMessage>}
            onLoadError={(reason) => setError(reason.message)}
            onLoadSuccess={({ numPages }) => {
              setPageCount(numPages);
              setPageNumber((current) => Math.min(current, numPages));
            }}
          >
            <Page pageNumber={pageNumber} width={fittedWidth} />
          </Document>
        )}
      </div>
    </div>
  );
}

function TextReader({ material }: MaterialReaderProps) {
  const [content, setContent] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const isMarkdown = getMaterialExtension(material) === "md";

  useEffect(() => {
    const controller = new AbortController();
    let isActive = true;
    setIsLoading(true);
    setError("");
    fetch(getMaterialContentUrl(material.course_id, material.id), { signal: controller.signal })
      .then((response) => {
        if (!response.ok) {
          throw new Error(`Request failed with status ${response.status}`);
        }
        return response.text();
      })
      .then((nextContent) => {
        if (isActive) {
          setContent(nextContent);
        }
      })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === "AbortError") {
          return;
        }
        if (isActive) {
          setError(reason instanceof Error ? reason.message : "文本读取失败");
        }
      })
      .finally(() => {
        if (isActive) {
          setIsLoading(false);
        }
      });
    return () => {
      isActive = false;
      controller.abort();
    };
  }, [material.course_id, material.id]);

  if (isLoading) {
    return <ReaderMessage>正在展开文本档案…</ReaderMessage>;
  }
  if (error) {
    return <ReaderMessage>文本读取失败，请下载原件后重试。</ReaderMessage>;
  }
  if (!isMarkdown) {
    return <pre className="plainTextReader">{content}</pre>;
  }
  return (
    <article className="markdownReader">
      <Markdown
        components={{
          a: ({ node: _node, ...props }) => <a {...props} rel="noopener noreferrer" target="_blank" />
        }}
        remarkPlugins={[remarkGfm]}
      >
        {content}
      </Markdown>
    </article>
  );
}

export default function MaterialReader({ material }: MaterialReaderProps) {
  const extension = getMaterialExtension(material);
  if (["pdf", "ppt", "pptx"].includes(extension)) {
    return <PdfReader material={material} />;
  }
  return <TextReader material={material} />;
}
