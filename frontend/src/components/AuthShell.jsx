import { Link } from "react-router-dom";
import { FiBookOpen, FiCheckCircle, FiGlobe, FiLock, FiMessageSquare } from "react-icons/fi";

export default function AuthShell({ title, subtitle, children, accent = "student" }) {
  return (
    <div className={`fqa-auth-page accent-${accent}`}>
      <div className="container py-4 py-lg-5">
        <div className="d-flex justify-content-between align-items-center mb-4">
          <Link to="/" className="fqa-auth-brand text-decoration-none">
            <span className="fqa-brand-mark"><FiBookOpen /></span>
            <span>
              <strong>Fee Query Assistant</strong>
              <small className="d-block">Education fee help desk</small>
            </span>
          </Link>
          <Link to="/" className="btn btn-sm btn-outline-light">Back to home</Link>
        </div>
        <div className="row g-4 align-items-stretch justify-content-center">
          <div className="col-lg-6 d-none d-lg-flex">
            <div className="fqa-auth-hero w-100">
              <span className="fqa-eyebrow light">Multilingual · Grounded · Role-based</span>
              <h1 className="display-6 fw-bold mt-3">Fee answers you can trace to an official source.</h1>
              <p className="text-white-75">
                Ask in English, Telugu, Hindi, Tamil or natural code-mixed phrases. Personal dues come only
                from your authorized student record; policy answers quote indexed fee documents.
              </p>
              <ul className="fqa-auth-points list-unstyled mb-0">
                <li><FiMessageSquare /> <span>Ask “How much fee is pending?” or “Hostel fee details cheppu.”</span></li>
                <li><FiGlobe /> <span>Language detection and normalization for four languages plus romanized input.</span></li>
                <li><FiCheckCircle /> <span>Page-level citations for document answers and an explicit “not found” when unsupported.</span></li>
                <li><FiLock /> <span>Separate Student, Parent and Administrator workspaces with strict data ownership.</span></li>
              </ul>
              <div className="fqa-auth-demo-note">
                Demonstration project with fictional data. Payments are offline fee-office records verified by an administrator.
              </div>
            </div>
          </div>
          <div className="col-lg-5">
            <div className="fqa-auth-card">
              <h2 className="h4 fw-bold mb-1">{title}</h2>
              {subtitle && <p className="text-muted small mb-4">{subtitle}</p>}
              {children}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
