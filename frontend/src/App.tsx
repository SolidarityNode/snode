import type { ReactNode } from "react";
import { Route, Routes } from "react-router";

import { useSession } from "./app/session";

import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { AdminPage } from "./pages/AdminPage";
import { ComparePage } from "./pages/ComparePage";
import { FindServicePage } from "./pages/FindServicePage";
import { HealthPage } from "./pages/HealthPage";
import { LoginPage } from "./pages/LoginPage";
import { MethodPage } from "./pages/MethodPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RunPage } from "./pages/RunPage";
import { ParametersPage } from "./pages/ParametersPage";
import { AccessibilityPage } from "./pages/AccessibilityPage";
import { ScenarioEditorPage } from "./pages/ScenarioEditorPage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { SignInLinkPage } from "./pages/SignInLinkPage";
import { StudyAreaPage } from "./pages/StudyAreaPage";
import { SubmissionEditPage, SubmissionPage, SubmissionsPage } from "./pages/SubmissionsPage";
import { HubCoveragePage } from "./pages/hub/HubCoveragePage";
import { HubChangesetPage, HubFacilitiesPage } from "./pages/hub/HubFacilitiesPage";
import { HubEdgesPage } from "./pages/hub/HubEdgesPage";
import { HubFacilityPage } from "./pages/hub/HubFacilityPage";
import { HubInstallationsPage } from "./pages/hub/HubInstallationsPage";
import { HubMunicipalityPage } from "./pages/hub/HubMunicipalityPage";
import { HubOnboardingPage } from "./pages/hub/HubOnboardingPage";
import { HubSourcesPage } from "./pages/hub/HubSourcesPage";
import { HubParameterSubmissionPage } from "./pages/hub/HubParameterSubmissionPage";
import { HubStudyAreasPage } from "./pages/hub/HubStudyAreasPage";

const auth = (element: ReactNode) => <RequireAuth>{element}</RequireAuth>;

/** Screens of the hub (DEPLOYMENT_MODE=hub, ADR 0012). */
function hubRoutes() {
  return (
    <>
      <Route index element={auth(<HubOnboardingPage />)} />
      <Route path="onboarding/:municipalityId" element={auth(<HubMunicipalityPage />)} />
      <Route path="onboarding/:municipalityId/edges" element={auth(<HubEdgesPage />)} />
      <Route path="sources" element={auth(<HubSourcesPage />)} />
      <Route path="coverage" element={auth(<HubCoveragePage />)} />
      <Route path="facilities" element={auth(<HubFacilitiesPage />)} />
      <Route path="facilities/:facilityId" element={auth(<HubFacilityPage />)} />
      <Route path="changesets/:changesetId" element={auth(<HubChangesetPage />)} />
      <Route
        path="parameter-submissions/:submissionId"
        element={auth(<HubParameterSubmissionPage />)}
      />
      <Route path="study-areas" element={auth(<HubStudyAreasPage />)} />
      <Route path="installations" element={auth(<HubInstallationsPage />)} />
    </>
  );
}

export function App() {
  const { config } = useSession();
  const hub = config?.deployment_mode === "hub";
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="login" element={<LoginPage />} />
        <Route path="sign-in" element={<SignInLinkPage />} />
        <Route path="profile" element={auth(<ProfilePage />)} />
        <Route path="health" element={<HealthPage />} />
        <Route path="method" element={auth(<MethodPage />)} />
        {hub && hubRoutes()}
        {!hub && (
          <>
            <Route path="submissions" element={auth(<SubmissionsPage />)} />
            <Route path="submissions/edit" element={auth(<SubmissionEditPage />)} />
            <Route path="submissions/:submissionId" element={auth(<SubmissionPage />)} />
          </>
        )}
        {!hub && (
          <Route
            index
            element={
              <RequireAuth>
                <StudyAreaPage />
              </RequireAuth>
            }
          />
        )}
        {!hub && (
          <Route
            path="find-service"
            element={
              <RequireAuth>
                <FindServicePage />
              </RequireAuth>
            }
          />
        )}
        <Route
          path="scenarios"
          element={
            <RequireAuth>
              <ScenariosPage />
            </RequireAuth>
          }
        />
        <Route
          path="scenarios/new"
          element={
            <RequireAuth>
              <ScenarioEditorPage />
            </RequireAuth>
          }
        />
        <Route
          path="scenarios/:scenarioId"
          element={
            <RequireAuth>
              <ScenarioEditorPage />
            </RequireAuth>
          }
        />
        <Route
          path="runs/:runId"
          element={
            <RequireAuth>
              <RunPage />
            </RequireAuth>
          }
        />
        <Route
          path="parameters"
          element={
            <RequireAuth>
              <ParametersPage />
            </RequireAuth>
          }
        />
        <Route
          path="runs/:runId/accessibility"
          element={
            <RequireAuth>
              <AccessibilityPage />
            </RequireAuth>
          }
        />
        <Route
          path="runs/:runId/compare"
          element={
            <RequireAuth>
              <ComparePage />
            </RequireAuth>
          }
        />
        <Route
          path="admin"
          element={
            <RequireAuth admin>
              <AdminPage />
            </RequireAuth>
          }
        />
      </Route>
    </Routes>
  );
}
