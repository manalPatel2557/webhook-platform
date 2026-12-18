"use client";
import { use } from "react";
import Nav from "../../../../nav";
import EndpointView from "../../../../endpoint-view";
import { api } from "@/lib/api";
import { canWrite } from "@/lib/role";
import { useMe } from "@/lib/useMe";

export default function EndpointPage({ params }: { params: Promise<{ app: string; endpoint: string }> }) {
  const { app, endpoint } = use(params);
  const writer = canWrite(useMe()?.role);
  return (
    <>
      <Nav />
      <main>
        <EndpointView app={app} endpoint={endpoint} call={api} writer={writer} pollTasks
          stream={`/api/proxy/apps/${app}/endpoints/${endpoint}/attempts/stream`} />
      </main>
    </>
  );
}
