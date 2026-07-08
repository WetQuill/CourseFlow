"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { Course, createCourse, fetchCourses, uploadMaterial } from "@/lib/api";

type Status = {
  tone: "idle" | "success" | "error";
  message: string;
};

const materialTypes = ["课件", "课堂笔记", "作业", "试卷", "复习资料", "其他"];

export default function CourseWorkspace() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [courseName, setCourseName] = useState("");
  const [semester, setSemester] = useState("");
  const [description, setDescription] = useState("");
  const [materialType, setMaterialType] = useState(materialTypes[0]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [status, setStatus] = useState<Status>({ tone: "idle", message: "" });

  const selectedCourse = useMemo(
    () => courses.find((course) => course.id === selectedCourseId) ?? null,
    [courses, selectedCourseId]
  );

  // Keep course loading reusable so create and upload flows can refresh counts.
  const loadCourses = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await fetchCourses();
      setCourses(data);
      setSelectedCourseId((currentId) => currentId ?? data[0]?.id ?? null);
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
        name: courseName,
        semester,
        description
      });
      setCourses((current) => [course, ...current]);
      setSelectedCourseId(course.id);
      setCourseName("");
      setSemester("");
      setDescription("");
      setStatus({ tone: "success", message: "课程已创建" });
    } catch (error) {
      setStatus({ tone: "error", message: error instanceof Error ? error.message : "课程创建失败" });
    } finally {
      setIsCreating(false);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedCourseId || !selectedFile) {
      setStatus({ tone: "error", message: "请选择课程和文件" });
      return;
    }

    setIsUploading(true);
    try {
      await uploadMaterial(selectedCourseId, selectedFile, materialType);
      setSelectedFile(null);
      setStatus({ tone: "success", message: "资料已上传" });
      await loadCourses();
    } catch (error) {
      setStatus({ tone: "error", message: error instanceof Error ? error.message : "资料上传失败" });
    } finally {
      setIsUploading(false);
    }
  }

  return (
    <main className="workspace">
      <section className="masthead">
        <div>
          <p className="eyebrow">CourseFlow Phase 01</p>
          <h1>课序 CourseFlow</h1>
        </div>
        <div className="pulseBlock">
          <span>{courses.length}</span>
          <small>courses</small>
        </div>
      </section>

      <section className="shell">
        <aside className="courseRail" aria-label="课程列表">
          <div className="sectionHeader">
            <h2>课程</h2>
            <button type="button" onClick={() => void loadCourses()} disabled={isLoading}>
              刷新
            </button>
          </div>

          <div className="courseList">
            {isLoading ? (
              <p className="muted">加载中...</p>
            ) : courses.length === 0 ? (
              <p className="muted">暂无课程</p>
            ) : (
              courses.map((course) => (
                <button
                  className={course.id === selectedCourseId ? "courseItem active" : "courseItem"}
                  key={course.id}
                  onClick={() => setSelectedCourseId(course.id)}
                  type="button"
                >
                  <strong>{course.name}</strong>
                  <span>{course.semester || "未设置学期"}</span>
                  <small>{course.material_count} 份资料</small>
                </button>
              ))
            )}
          </div>
        </aside>

        <section className="workPanel">
          <div className="panelTopline">
            <div>
              <p className="eyebrow">Workspace</p>
              <h2>{selectedCourse?.name ?? "创建第一门课程"}</h2>
            </div>
            {status.message ? <p className={`status ${status.tone}`}>{status.message}</p> : null}
          </div>

          <div className="formGrid">
            <form className="module" onSubmit={handleCreateCourse}>
              <h3>新建课程</h3>
              <label>
                课程名称
                <input
                  onChange={(event) => setCourseName(event.target.value)}
                  placeholder="自动控制原理"
                  value={courseName}
                />
              </label>
              <label>
                学期
                <input
                  onChange={(event) => setSemester(event.target.value)}
                  placeholder="2026 春季学期"
                  value={semester}
                />
              </label>
              <label>
                备注
                <textarea
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="考试范围、教师、教材版本"
                  value={description}
                />
              </label>
              <button className="primaryAction" disabled={isCreating} type="submit">
                {isCreating ? "创建中..." : "创建课程"}
              </button>
            </form>

            <form className="module uploadModule" onSubmit={handleUpload}>
              <h3>上传资料</h3>
              <label>
                目标课程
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
              <label>
                资料类型
                <select onChange={(event) => setMaterialType(event.target.value)} value={materialType}>
                  {materialTypes.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </label>
              <label className="fileDrop">
                <span>{selectedFile ? selectedFile.name : "选择 PPT、PDF、Word、图片或笔记"}</span>
                <input onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)} type="file" />
              </label>
              <button className="primaryAction accent" disabled={isUploading || courses.length === 0} type="submit">
                {isUploading ? "上传中..." : "上传资料"}
              </button>
            </form>
          </div>
        </section>
      </section>
    </main>
  );
}
