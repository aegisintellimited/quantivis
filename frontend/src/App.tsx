import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AssessmentInvestmentsPage } from "./pages/AssessmentInvestments";
import { AssessmentInvestmentAnalysisPage } from "./pages/AssessmentInvestmentAnalysis";
import { AssessmentQuestionnairePage } from "./pages/AssessmentQuestionnaire";
import { AssessmentResultsPage } from "./pages/AssessmentResults";
import { AssessmentReviewPage } from "./pages/AssessmentReview";
import { DashboardPage } from "./pages/Dashboard";
import { ExecutiveReportPage } from "./pages/ExecutiveReport";
import { LoginPage } from "./pages/Login";
import { RegisterPage } from "./pages/Register";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppShell>
              <DashboardPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/questionnaire"
        element={
          <ProtectedRoute>
            <AppShell>
              <AssessmentQuestionnairePage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/investments"
        element={
          <ProtectedRoute>
            <AppShell>
              <AssessmentInvestmentsPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/review"
        element={
          <ProtectedRoute>
            <AppShell>
              <AssessmentReviewPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/results"
        element={
          <ProtectedRoute>
            <AppShell>
              <AssessmentResultsPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/investment-analysis"
        element={
          <ProtectedRoute>
            <AppShell>
              <AssessmentInvestmentAnalysisPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/assessments/:id/executive-summary"
        element={
          <ProtectedRoute>
            <AppShell>
              <ExecutiveReportPage />
            </AppShell>
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
