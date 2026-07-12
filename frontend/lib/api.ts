export type Course = {
  id: number;
  name: string;
  semester: string | null;
  description: string | null;
  owner_id: number | null;
  material_count: number;
  created_at: string;
  updated_at: string;
};

export type Material = {
  id: number;
  course_id: number;
  filename: string;
  original_filename: string;
  content_type: string | null;
  file_size: number;
  storage_path: string;
  material_type: string | null;
  created_at: string;
};

export type AutoMaterialUpload = {
  material: Material;
  course: Course;
  course_auto_created: boolean;
  detected_course_name: string;
  match_confidence: string;
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const PREVIEWABLE_EXTENSIONS = new Set(["pdf", "ppt", "pptx", "png", "jpg", "jpeg", "webp", "gif", "txt", "md"]);

// Central response parser keeps user-facing errors consistent across the UI.
async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const errorBody = await response.json().catch(() => null);
    const message = errorBody?.detail ?? `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export async function fetchCourses(): Promise<Course[]> {
  const response = await fetch(`${API_BASE_URL}/api/courses`, { cache: "no-store" });
  return parseResponse<Course[]>(response);
}

export async function fetchCourseMaterials(courseId: number): Promise<Material[]> {
  const response = await fetch(`${API_BASE_URL}/api/courses/${courseId}/materials`, { cache: "no-store" });
  return parseResponse<Material[]>(response);
}

export function getMaterialContentUrl(courseId: number, materialId: number, download = false): string {
  const query = download ? "?download=true" : "";
  return `${API_BASE_URL}/api/courses/${courseId}/materials/${materialId}/content${query}`;
}

export function getMaterialPreviewUrl(courseId: number, materialId: number): string {
  return `${API_BASE_URL}/api/courses/${courseId}/materials/${materialId}/preview`;
}

export function getMaterialExtension(material: Material): string {
  return material.original_filename.split(".").pop()?.toLowerCase() || "file";
}

export function canPreviewMaterial(material: Material): boolean {
  const contentType = material.content_type?.toLowerCase() ?? "";
  return (
    contentType === "application/pdf" ||
    contentType.startsWith("image/") ||
    contentType.startsWith("text/") ||
    PREVIEWABLE_EXTENSIONS.has(getMaterialExtension(material))
  );
}

export async function createCourse(payload: {
  name: string;
  semester?: string;
  description?: string;
}): Promise<Course> {
  const response = await fetch(`${API_BASE_URL}/api/courses`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(payload)
  });

  return parseResponse<Course>(response);
}

export async function uploadMaterial(courseId: number, file: File, materialType: string): Promise<Material> {
  const formData = new FormData();
  formData.append("file", file);
  if (materialType) {
    formData.append("material_type", materialType);
  }

  const response = await fetch(`${API_BASE_URL}/api/courses/${courseId}/materials`, {
    method: "POST",
    body: formData
  });

  return parseResponse<Material>(response);
}

export async function uploadMaterialAuto(file: File, materialType: string): Promise<AutoMaterialUpload> {
  const formData = new FormData();
  formData.append("file", file);
  if (materialType) {
    formData.append("material_type", materialType);
  }

  const response = await fetch(`${API_BASE_URL}/api/courses/auto-materials`, {
    method: "POST",
    body: formData
  });

  return parseResponse<AutoMaterialUpload>(response);
}
