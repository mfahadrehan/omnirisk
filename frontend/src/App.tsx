import { NavLink, Route, Routes } from "react-router-dom";
import ApplyPage from "./pages/ApplyPage";
import ResultPage from "./pages/ResultPage";
import QueuePage from "./pages/QueuePage";

export default function App() {
  return (
    <>
      <header className="topbar">
        <div className="brand">OmniRisk</div>
        <nav>
          <NavLink to="/" end>New application</NavLink>
          <NavLink to="/queue">Reviewer queue</NavLink>
        </nav>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<ApplyPage />} />
          <Route path="/applications/:id" element={<ResultPage />} />
          <Route path="/queue" element={<QueuePage />} />
          <Route path="*" element={<p>Page not found.</p>} />
        </Routes>
      </main>
    </>
  );
}
