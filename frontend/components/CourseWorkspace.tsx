"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { Course, createCourse, fetchCourses, uploadMaterial, uploadMaterialAuto } from "@/lib/api";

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

  const selectedCourse = useMemo(
    () => courses.find((course) => course.id === selectedCourseId) ?? null,
    [courses, selectedCourseId]
  );

  const totalMaterials = useMemo(
    () => courses.reduce((sum, course) => sum + course.material_count, 0),
    [courses]
  );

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

  useEffect(() => {
    void loadCourses();
  }, [loadCourses]);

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
        </section>
      </section>

      {status.message ? (
        <p className={`toast ${status.tone}`} role="status" aria-live="polite">
          {status.message}
        </p>
      ) : null}
    </main>
  );
}
