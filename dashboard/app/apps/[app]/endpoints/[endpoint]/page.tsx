"use client";
import { use } from "react";
import Nav from "../../../../nav";
import EndpointView from "../../../../endpoint-view";
import { api } from "@/lib/api";

export default function EndpointPage({ params }: { params: Promise<{ app: string; endpoint: string }> }) {
  const { app, endpoint } = use(params);
  return (
    <>
      <Nav />
      <main>
        <EndpointView app={app} endpoint={endpoint} call={api}
          stream={`/api/proxy/apps/${app}/endpoints/${endpoint}/attempts/stream`} />
      </main>
    </>
  );
}
