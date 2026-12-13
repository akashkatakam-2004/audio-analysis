import { Navigate, Route, Routes } from "react-router-dom";
import AudioSummary from "./pages/AudioSummary";

export default function App() {
  return (
    <Routes>
      <Route index element={<AudioSummary />} />
      <Route path="/recordings/:recordingId" element={<AudioSummary />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
