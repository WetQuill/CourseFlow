"use client";

import { CSSProperties, FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";

import {
  Course,
  Material,
  canPreviewMaterial,
  createCourse,
  fetchCourseMaterials,
  fetchCourses,
  getMaterialContentUrl,
  getMaterialExtension,
  uploadMaterial,
  uploadMaterialAuto
} from "@/lib/api";

const MaterialReader = dynamic(() => import("@/components/MaterialReader"), {
  loading: () => <div className="readerModuleLoading">正在装载档案阅读器…</div>,
  ssr: false
});

type Status = {
  tone: "idle" | "success" | "error";
  message: string;
};

const materialTypes = ["课件", "课堂笔记", "作业", "试卷", "复习资料", "其他"];
const uploadModes = [
  { label: "智能识别", value: "auto" },
  { label: "指定课程", value: "manual" }
] as const;

type UploadMode = (typeof uploadModes)[number]["value"];
type MaterialSort = "newest" | "name" | "size";

function formatFileSize(size: number) {
  if (size < 1024) {
    return `${size} B`;
  }

  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }

  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit"
  }).format(new Date(value));
}

function formatArchiveDate(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(new Date(value));
}

function formatBadge(material: Material) {
  const extension = getMaterialExtension(material).toUpperCase();
  return extension === "FILE" ? "DOC" : extension.slice(0, 4);
}

export default function CourseWorkspace() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [courseName, setCourseName] = useState("");
  const [semester, setSemester] = useState("");
  const [description, setDescription] = useState("");
  const [uploadMode, setUploadMode] = useState<UploadMode>("auto");
  const [materialType, setMaterialType] = useState(materialTypes[0]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [status, setStatus] = useState<Status>({ tone: "idle", message: "" });
  const [materials, setMaterials] = useState<Material[]>([]);
  const [isMaterialsLoading, setIsMaterialsLoading] = useState(false);
  const [materialsError, setMaterialsError] = useState("");
  const [materialSearch, setMaterialSearch] = useState("");
  const [materialFilter, setMaterialFilter] = useState("all");
  const [materialSort, setMaterialSort] = useState<MaterialSort>("newest");
  const [previewMaterial, setPreviewMaterial] = useState<Material | null>(null);
  const materialsRequest = useRef(0);

  const selectedCourse = useMemo(
    () => courses.find((course) => course.id === selectedCourseId) ?? null,
    [courses, selectedCourseId]
  );

  const totalMaterials = useMemo(
    () => courses.reduce((sum, course) => sum + course.material_count, 0),
    [courses]
  );

  const courseMaterialSize = useMemo(
    () => materials.reduce((sum, material) => sum + material.file_size, 0),
    [materials]
  );

  const availableMaterialTypes = useMemo(
    () => Array.from(new Set(materials.map((material) => material.material_type).filter(Boolean) as string[])).sort(),
    [materials]
  );

  const visibleMaterials = useMemo(() => {
    const query = materialSearch.trim().toLocaleLowerCase("zh-CN");
    const filtered = materials.filter((material) => {
      const matchesSearch = !query || material.original_filename.toLocaleLowerCase("zh-CN").includes(query);
      const matchesType = materialFilter === "all" || material.material_type === materialFilter;
      return matchesSearch && matchesType;
    });

    return [...filtered].sort((left, right) => {
      if (materialSort === "name") {
        return left.original_filename.localeCompare(right.original_filename, "zh-CN");
      }
      if (materialSort === "size") {
        return right.file_size - left.file_size;
      }
      return new Date(right.created_at).getTime() - new Date(left.created_at).getTime() || right.id - left.id;
    });
  }, [materialFilter, materialSearch, materialSort, materials]);

  // Course loading is shared by the initial render and mutations that refresh counts.
  const loadCourses = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await fetchCourses();
      setCourses(data);
      setSelectedCourseId((currentId) => {
        if (currentId && data.some((course) => course.id === currentId)) {
          return currentId;
        }
        return data[0]?.id ?? null;
      });
    } catch (error) {
      setStatus({ tone: "error", message: error instanceof Error ? error.message : "课程加载失败" });
    } finally {
      setIsLoading(false);
    }
  }, []);

  const loadMaterials = useCallback(async (courseId: number) => {
    const requestId = ++materialsRequest.current;
    setIsMaterialsLoading(true);
    setMaterialsError("");
    try {
      const data = await fetchCourseMaterials(courseId);
      if (requestId === materialsRequest.current) {
        setMaterials(data);
      }
    } catch (error) {
      if (requestId === materialsRequest.current) {
        setMaterials([]);
        setMaterialsError(error instanceof Error ? error.message : "资料档案读取失败");
      }
    } finally {
      if (requestId === materialsRequest.current) {
        setIsMaterialsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadCourses();
  }, [loadCourses]);

  useEffect(() => {
    setMaterialSearch("");
    setMaterialFilter("all");
    setPreviewMaterial(null);
    if (selectedCourseId) {
      void loadMaterials(selectedCourseId);
    } else {
      materialsRequest.current += 1;
      setMaterials([]);
      setIsMaterialsLoading(false);
      setMaterialsError("");
    }
  }, [loadMaterials, selectedCourseId]);

  useEffect(() => {
    if (!previewMaterial) {
      return;
    }

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setPreviewMaterial(null);
      }
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [previewMaterial]);

  async function handleCreateCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!courseName.trim()) {
      setStatus({ tone: "error", message: "请输入课程名称" });
      return;
    }

    setIsCreating(true);
    try {
      const course = await createCourse({
        name: courseName.trim(),
        semester: semester.trim(),
        description: description.trim()
      });
      setCourses((current) => [course, ...current]);
      setSelectedCourseId(course.id);
      setCourseName("");
      setSemester("");
      setDescription("");
      setStatus({ tone: "success", message: "课程已进入课序" });
    } catch (error) {
      setStatus({ tone: "error", message: error instanceof Error ? error.message : "课程创建失败" });
    } finally {
      setIsCreating(false);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) {
      setStatus({ tone: "error", message: "请选择文件" });
      return;
    }

    if (uploadMode === "manual" && !selectedCourseId) {
      setStatus({ tone: "error", message: "请选择课程" });
      return;
    }

    setIsUploading(true);
    try {
      let nextSelectedCourseId = selectedCourseId;
      if (uploadMode === "auto") {
        const result = await uploadMaterialAuto(selectedFile, materialType);
        nextSelectedCourseId = result.course.id;
        setStatus({
          tone: "success",
          message: result.course_auto_created
            ? `已识别为 ${result.detected_course_name}，并自动创建课程`
            : `已识别为 ${result.detected_course_name}，资料已归档`
        });
      } else if (selectedCourseId) {
        await uploadMaterial(selectedCourseId, selectedFile, materialType);
        setStatus({ tone: "success", message: "资料已归档" });
      }

      setSelectedFile(null);
      setFileInputKey((current) => current + 1);
      await loadCourses();
      setSelectedCourseId(nextSelectedCourseId);
      if (nextSelectedCourseId) {
        await loadMaterials(nextSelectedCourseId);
      }
    } catch (error) {
      setStatus({ tone: "error", message: error instanceof Error ? error.message : "资料上传失败" });
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <main className="courseflow">
      <header className="topDeck">
        <div className="brandCluster">
          <span className="brandSeal" aria-hidden="true">
            CF
          </span>
          <div>
            <p className="deckLabel">Phase 01 / Local Archive</p>
            <h1>课序 CourseFlow</h1>
          </div>
        </div>

        <div className="deckMetrics" aria-label="课程资料概览">
          <div>
            <strong>{courses.length}</strong>
            <span>课程</span>
          </div>
          <div>
            <strong>{totalMaterials}</strong>
            <span>资料</span>
          </div>
          <div>
            <strong>{isLoading ? "..." : "OK"}</strong>
            <span>接口</span>
          </div>
        </div>
      </header>

      <section className="consoleGrid">
        <aside className="courseIndex" aria-label="课程索引">
          <div className="indexHeader">
            <div>
              <p className="deckLabel">Course Index</p>
              <h2>课程索引</h2>
            </div>
            <button className="smallButton" type="button" onClick={() => void loadCourses()} disabled={isLoading}>
              {isLoading ? "同步中" : "同步"}
            </button>
          </div>

          <div className="courseStack">
            {isLoading ? (
              <div className="emptyPanel">正在读取课程</div>
            ) : courses.length === 0 ? (
              <div className="emptyPanel">还没有课程</div>
            ) : (
              courses.map((course, index) => (
                <button
                  className={course.id === selectedCourseId ? "courseTicket active" : "courseTicket"}
                  key={course.id}
                  onClick={() => setSelectedCourseId(course.id)}
                  type="button"
                >
                  <span className="ticketNumber">{String(index + 1).padStart(2, "0")}</span>
                  <span className="ticketBody">
                    <strong>{course.name}</strong>
                    <span>{course.semester || "未设置学期"}</span>
                  </span>
                  <span className="ticketCount">{course.material_count}</span>
                </button>
              ))
            )}
          </div>
        </aside>

        <section className="missionDesk">
          <div className="deskRibbon">
            <div>
              <p className="deckLabel">Active Course</p>
              <h2>{selectedCourse?.name ?? "建立第一门课程档案"}</h2>
              <p>
                {selectedCourse?.description ||
                  "资料上传时可根据文件名自动识别课程并归档，后续阶段再接入解析、检索和复习生成。"}
              </p>
            </div>
            <div className="ribbonStamp">
              <span>{selectedCourse?.material_count ?? 0}</span>
              <small>份资料</small>
            </div>
          </div>

          <div className="workGrid">
            <form className="controlPanel createPanel" onSubmit={handleCreateCourse}>
              <div className="panelHeader">
                <p className="deckLabel">New Course</p>
                <h3>新建课程</h3>
              </div>

              <label className="field">
                <span>课程名称</span>
                <input
                  onChange={(event) => setCourseName(event.target.value)}
                  placeholder="自动控制原理"
                  value={courseName}
                />
              </label>

              <label className="field">
                <span>学期</span>
                <input
                  onChange={(event) => setSemester(event.target.value)}
                  placeholder="2026 春季学期"
                  value={semester}
                />
              </label>

              <label className="field">
                <span>备注</span>
                <textarea
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="教师、教材、考试范围"
                  value={description}
                />
              </label>

              <button className="primaryButton" disabled={isCreating} type="submit">
                {isCreating ? "创建中" : "创建课程"}
              </button>
            </form>

            <form className="controlPanel uploadPanel" onSubmit={handleUpload}>
              <div className="panelHeader">
                <p className="deckLabel">Material Intake</p>
                <h3>资料上传</h3>
              </div>

              <div className="modeSwitch" aria-label="上传归档方式">
                {uploadModes.map((mode) => (
                  <button
                    className={uploadMode === mode.value ? "modeButton active" : "modeButton"}
                    key={mode.value}
                    onClick={() => setUploadMode(mode.value)}
                    type="button"
                  >
                    {mode.label}
                  </button>
                ))}
              </div>

              <p className="uploadHint">
                {uploadMode === "auto"
                  ? "文件名包含课程名即可自动归档，例如：自动控制原理_第1章.pdf"
                  : "文件名不含课程名时，可手动指定课程。"}
              </p>

              <div className={uploadMode === "manual" ? "selectRow" : "selectRow single"}>
                {uploadMode === "manual" ? (
                  <label className="field">
                    <span>目标课程</span>
                    <select
                      onChange={(event) => setSelectedCourseId(Number(event.target.value))}
                      value={selectedCourseId ?? ""}
                    >
                      <option disabled value="">
                        选择课程
                      </option>
                      {courses.map((course) => (
                        <option key={course.id} value={course.id}>
                          {course.name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                <label className="field">
                  <span>资料类型</span>
                  <select onChange={(event) => setMaterialType(event.target.value)} value={materialType}>
                    {materialTypes.map((type) => (
                      <option key={type} value={type}>
                        {type}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className={selectedFile ? "uploadSlot filled" : "uploadSlot"}>
                <span className="slotTitle">{selectedFile ? selectedFile.name : "选择资料文件"}</span>
                <span className="slotMeta">{selectedFile ? formatFileSize(selectedFile.size) : "PDF / PPT / DOCX / 图片"}</span>
                <input
                  accept=".pdf,.ppt,.pptx,.doc,.docx,.png,.jpg,.jpeg,.webp,.txt,.md"
                  key={fileInputKey}
                  onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
                  type="file"
                />
              </label>

              <button
                className="primaryButton dark"
                disabled={isUploading || (uploadMode === "manual" && courses.length === 0)}
                type="submit"
              >
                {isUploading ? "归档中" : uploadMode === "auto" ? "智能归档" : "上传资料"}
              </button>
            </form>

            <section className="courseBrief" aria-label="当前课程摘要">
              <div>
                <p className="deckLabel">Course Dossier</p>
                <h3>{selectedCourse?.name ?? "等待课程"}</h3>
              </div>

              <dl className="briefList">
                <div>
                  <dt>学期</dt>
                  <dd>{selectedCourse?.semester || "未设置"}</dd>
                </div>
                <div>
                  <dt>资料</dt>
                  <dd>{selectedCourse ? `${selectedCourse.material_count} 份` : "0 份"}</dd>
                </div>
                <div>
                  <dt>更新</dt>
                  <dd>{selectedCourse ? formatDate(selectedCourse.updated_at) : "--"}</dd>
                </div>
              </dl>

              <div className="nextQueue">
                <span>解析</span>
                <span>OCR</span>
                <span>向量检索</span>
                <span>复习计划</span>
              </div>
            </section>
          </div>

          <section className="materialArchive" aria-labelledby="material-archive-title">
            <header className="archiveHeader">
              <div>
                <p className="deckLabel">Material Archive / Local Storage</p>
                <h2 id="material-archive-title">资料档案</h2>
                <p className="archiveCourseName">{selectedCourse?.name ?? "选择课程后读取资料"}</p>
              </div>
              <div className="archiveMetrics" aria-label="当前课程资料统计">
                <div>
                  <strong>{materials.length}</strong>
                  <span>文件</span>
                </div>
                <div>
                  <strong>{formatFileSize(courseMaterialSize)}</strong>
                  <span>占用空间</span>
                </div>
              </div>
            </header>

            <div className="archiveToolbar">
              <label className="archiveSearch">
                <span>检索文件名</span>
                <input
                  disabled={!selectedCourse}
                  onChange={(event) => setMaterialSearch(event.target.value)}
                  placeholder="输入关键词定位档案…"
                  type="search"
                  value={materialSearch}
                />
              </label>
              <label className="archiveSelect">
                <span>资料类型</span>
                <select
                  disabled={!selectedCourse}
                  onChange={(event) => setMaterialFilter(event.target.value)}
                  value={materialFilter}
                >
                  <option value="all">全部类型</option>
                  {availableMaterialTypes.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </label>
              <label className="archiveSelect">
                <span>档案排序</span>
                <select
                  disabled={!selectedCourse}
                  onChange={(event) => setMaterialSort(event.target.value as MaterialSort)}
                  value={materialSort}
                >
                  <option value="newest">最近上传</option>
                  <option value="name">文件名称</option>
                  <option value="size">文件大小</option>
                </select>
              </label>
              <button
                className="archiveSync"
                disabled={!selectedCourse || isMaterialsLoading}
                onClick={() => selectedCourseId && void loadMaterials(selectedCourseId)}
                type="button"
              >
                {isMaterialsLoading ? "读取中" : "刷新档案"}
              </button>
            </div>

            <div className="archiveColumnLabels" aria-hidden="true">
              <span>编号 / 文件</span>
              <span>类型</span>
              <span>文件大小</span>
              <span>归档时间</span>
              <span>操作</span>
            </div>

            <div className="archiveBody" aria-live="polite">
              {isMaterialsLoading ? (
                <div className="archiveLoading" role="status">
                  {[0, 1, 2].map((item) => (
                    <span key={item} />
                  ))}
                  <p>正在调取课程档案</p>
                </div>
              ) : materialsError ? (
                <div className="archiveEmpty errorState">
                  <span aria-hidden="true">!</span>
                  <strong>档案读取中断</strong>
                  <p>{materialsError}</p>
                  <button onClick={() => selectedCourseId && void loadMaterials(selectedCourseId)} type="button">
                    重新读取
                  </button>
                </div>
              ) : !selectedCourse ? (
                <div className="archiveEmpty">
                  <span aria-hidden="true">00</span>
                  <strong>尚未选定课程</strong>
                  <p>从左侧课程索引选择一门课程，资料档案会在这里展开。</p>
                </div>
              ) : materials.length === 0 ? (
                <div className="archiveEmpty">
                  <span aria-hidden="true">00</span>
                  <strong>空档案</strong>
                  <p>这门课程还没有文件，可从上方资料上传台归档第一份资料。</p>
                </div>
              ) : visibleMaterials.length === 0 ? (
                <div className="archiveEmpty compact">
                  <span aria-hidden="true">∅</span>
                  <strong>没有匹配档案</strong>
                  <p>调整文件名关键词或资料类型后重试。</p>
                </div>
              ) : (
                <ol className="materialList">
                  {visibleMaterials.map((material, index) => {
                    const previewable = canPreviewMaterial(material);
                    return (
                      <li className="materialRecord" key={material.id} style={{ "--record-index": index } as CSSProperties}>
                        <div className="recordIdentity">
                          <span className="fileBadge" aria-hidden="true">
                            {formatBadge(material)}
                          </span>
                          <div>
                            <strong>{material.original_filename}</strong>
                            <span>CF-{String(material.id).padStart(4, "0")}</span>
                          </div>
                        </div>
                        <span className="recordType" data-label="类型">
                          {material.material_type || "未分类"}
                        </span>
                        <span className="recordMeta" data-label="大小">
                          {formatFileSize(material.file_size)}
                        </span>
                        <time className="recordMeta" data-label="归档" dateTime={material.created_at}>
                          {formatArchiveDate(material.created_at)}
                        </time>
                        <div className="recordActions">
                          {previewable ? (
                            <button onClick={() => setPreviewMaterial(material)} type="button">
                              打开
                            </button>
                          ) : null}
                          <a
                            href={getMaterialContentUrl(material.course_id, material.id, true)}
                            rel="noreferrer"
                            target="_blank"
                          >
                            {previewable ? "下载" : "下载查看"}
                          </a>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          </section>
        </section>
      </section>

      {previewMaterial ? (
        <div className="previewScrim" onMouseDown={() => setPreviewMaterial(null)} role="presentation">
          <section
            aria-labelledby="preview-title"
            aria-modal="true"
            className="previewDialog"
            onMouseDown={(event) => event.stopPropagation()}
            role="dialog"
          >
            <header className="previewHeader">
              <div>
                <p className="deckLabel">Archive Reader / CF-{String(previewMaterial.id).padStart(4, "0")}</p>
                <h2 id="preview-title">{previewMaterial.original_filename}</h2>
              </div>
              <div className="previewActions">
                <a
                  href={getMaterialContentUrl(previewMaterial.course_id, previewMaterial.id, true)}
                  rel="noreferrer"
                  target="_blank"
                >
                  下载原件
                </a>
                <button autoFocus aria-label="关闭文件预览" onClick={() => setPreviewMaterial(null)} type="button">
                  ×
                </button>
              </div>
            </header>
            <div className="previewViewport">
              {previewMaterial.content_type?.startsWith("image/") ||
              ["png", "jpg", "jpeg", "webp", "gif"].includes(getMaterialExtension(previewMaterial)) ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  alt={previewMaterial.original_filename}
                  src={getMaterialContentUrl(previewMaterial.course_id, previewMaterial.id)}
                />
              ) : (
                <MaterialReader material={previewMaterial} />
              )}
            </div>
          </section>
        </div>
      ) : null}

      {status.message ? (
        <p className={`toast ${status.tone}`} role="status" aria-live="polite">
          {status.message}
        </p>
      ) : null}
    </main>
  );
}
