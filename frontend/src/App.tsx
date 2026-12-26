import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { Loading } from "./components/ui";
import Browse from "./pages/Browse";
import CommunityDetail from "./pages/CommunityDetail";
import Communities from "./pages/Communities";
import Home from "./pages/Home";
import ListingDetail from "./pages/ListingDetail";
import Login from "./pages/Login";
import MyItems from "./pages/MyItems";
import NotFound from "./pages/NotFound";
import Notifications from "./pages/Notifications";
import Profile from "./pages/Profile";
import Register from "./pages/Register";
import Requests from "./pages/Requests";
import Search from "./pages/Search";
import Wanted from "./pages/Wanted";

// Heavy dependencies (maps, charts) load only on the pages that need them.
const ListingNew = lazy(() => import("./pages/ListingNew"));
const ListingEdit = lazy(() => import("./pages/ListingEdit"));
const CommunityNew = lazy(() => import("./pages/CommunityNew"));
const Impact = lazy(() => import("./pages/Impact"));
const Admin = lazy(() => import("./pages/Admin"));
const Learning = lazy(() => import("./pages/Learning"));

const guard = (el: React.ReactNode, platformAdmin = false) => <RequireAuth platformAdmin={platformAdmin}>{el}</RequireAuth>;

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="login" element={<Login />} />
          <Route path="register" element={<Register />} />
          <Route path="browse" element={<Browse />} />
          <Route path="search" element={<Search />} />
          <Route path="impact" element={<Impact />} />
          <Route path="communities" element={<Communities />} />
          <Route path="communities/new" element={guard(<CommunityNew />)} />
          <Route path="communities/:id" element={<CommunityDetail />} />
          <Route path="listings/new" element={guard(<ListingNew />)} />
          <Route path="listings/:id" element={<ListingDetail />} />
          <Route path="listings/:id/edit" element={guard(<ListingEdit />)} />
          <Route path="my-items" element={guard(<MyItems />)} />
          <Route path="requests" element={guard(<Requests />)} />
          <Route path="wanted" element={guard(<Wanted />)} />
          <Route path="notifications" element={guard(<Notifications />)} />
          <Route path="profile" element={guard(<Profile />)} />
          <Route path="admin" element={guard(<Admin />)} />
          <Route path="admin/learning" element={guard(<Learning />, true)} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
