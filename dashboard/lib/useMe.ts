"use client";
import { useEffect, useState } from "react";
import { api, session } from "@/lib/api";
import { roleIn, type Membership } from "@/lib/role";

export type Me = { user: { email: string }; memberships: Membership[]; role: string };

// one request per page load, shared by the nav and the page; switching tenant reloads the page
let loading: Promise<Me> | null = null;

async function fetchMe(): Promise<Me> {
  const res = await session("GET");
  if (!res.ok) {
    window.location.href = "/login";
    throw new Error("Not signed in.");
  }
  const me = (await res.json()) as Omit<Me, "role">;
  // the selected tenant is in an HttpOnly cookie, so the API is asked which one it is
  const tenant = await api<{ id: string }>("/tenant").catch(() => null);
  return { ...me, role: roleIn(me.memberships, tenant?.id) };
}

/** The signed-in user and their role in the selected tenant; null while loading. */
export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    loading ??= fetchMe();
    loading.then(setMe, () => { loading = null; });
  }, []);
  return me;
}
