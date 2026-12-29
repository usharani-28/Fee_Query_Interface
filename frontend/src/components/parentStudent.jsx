import { useCallback, useEffect, useState } from "react";
import { FiChevronDown } from "react-icons/fi";
import api, { errorMessage, unwrap } from "../services/api";

const STORAGE_KEY = "fqa_parent_student_id";

export function useParentStudent() {
  const [students, setStudents] = useState([]);
  const [selectedId, setSelectedId] = useState(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? Number(raw) : null;
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/api/parent/students");
      const list = unwrap(res)?.students || [];
      setStudents(list);
      setSelectedId((current) => {
        if (current && list.some((s) => s.id === current)) return current;
        return list.length ? list[0].id : null;
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (selectedId) localStorage.setItem(STORAGE_KEY, String(selectedId));
  }, [selectedId]);

  const selectedStudent = students.find((s) => s.id === selectedId) || null;
  return { students, selectedId, setSelectedId, selectedStudent, loading, error, reload: load };
}

export function ChildSelector({ students, selectedId, onChange, label = "Viewing child" }) {
  if (!students?.length) return null;
  return (
    <div className="fqa-child-selector">
      <label className="form-label small fw-semibold mb-1" htmlFor="child-select">{label}</label>
      <div className="position-relative">
        <select id="child-select" className="form-select fw-semibold" value={selectedId || ""} onChange={(e) => onChange(Number(e.target.value))}>
          {students.map((s) => (
            <option key={s.id} value={s.id}>
              {s.full_name} · {s.roll_number} · {s.department} · Year {s.year_of_study}, Sem {s.semester}
            </option>
          ))}
        </select>
        <FiChevronDown className="position-absolute top-50 end-0 translate-middle-y me-3 pe-none text-muted" style={{ pointerEvents: "none" }} />
      </div>
      <div className="small text-muted mt-1">Only students linked to your parent account by the administrator are shown. One child is viewed at a time.</div>
    </div>
  );
}
