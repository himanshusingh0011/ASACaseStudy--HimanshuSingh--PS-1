import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "@fontsource/geist-sans/400.css";
import "@fontsource/geist-sans/500.css";
import "@fontsource/geist-sans/600.css";
import "@fontsource/geist-mono/400.css";
import "@fontsource/geist-mono/500.css";
import "./styles.css";
import { AppStateProvider } from "./lib/app-state";
import { Layout } from "./components/Layout";
import { ProcessPage } from "./pages/ProcessPage";
import { RunPage } from "./pages/RunPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { QueuesPage } from "./pages/QueuesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ReferencePage } from "./pages/ReferencePage";
import { RulesPage } from "./pages/RulesPage";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AppStateProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<ProcessPage />} />
            <Route path="/runs/:runId" element={<RunPage />} />
            <Route path="/scenarios" element={<ScenariosPage />} />
            <Route path="/queues" element={<QueuesPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/reference" element={<ReferencePage />} />
            <Route path="/rules" element={<RulesPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </AppStateProvider>
    </BrowserRouter>
  </StrictMode>,
);
