"use client";
/* Private images require the signed-in browser cookie; the Next image proxy cannot forward it. */
/* eslint-disable @next/next/no-img-element */
import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ApiError, request, taskMediaUrl } from "@/lib/api/client";
import { Card, CardHeader, CardTitle, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
export type JobMedia = {
  id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  uploaded_at: string;
  uploaded_by_name: string;
};
export const MEDIA_ACCEPT =
  "image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm,.mov";
export function validateJobMedia(file: File) {
  const video = /\.(mp4|mov|webm)$/i.test(file.name);
  if (!/\.(jpg|jpeg|png|webp|mp4|mov|webm)$/i.test(file.name))
    return "Use JPG, PNG, WEBP, MP4, MOV or WEBM";
  if (file.size === 0 || file.size > (video ? 50 : 10) * 1024 * 1024)
    return video
      ? "Video must be 50 MB or smaller"
      : "Photo must be 10 MB or smaller";
  return null;
}
export async function uploadJobMedia(taskId: string, file: File) {
  const invalid = validateJobMedia(file);
  if (invalid) throw new Error(invalid);
  const form = new FormData();
  const types: Record<string, string> = {
    jpg: "image/jpeg",
    jpeg: "image/jpeg",
    png: "image/png",
    webp: "image/webp",
    mp4: "video/mp4",
    mov: "video/quicktime",
    webm: "video/webm",
  };
  const typed = file.type
    ? file
    : new File([file], file.name, {
        type: types[file.name.split(".").at(-1)!.toLowerCase()],
      });
  form.append("file", typed);
  return request<JobMedia>(`/tasks/${taskId}/media`, {
    method: "POST",
    formData: form,
  });
}
export function PendingJobMedia({
  files,
  onChange,
}: {
  files: File[];
  onChange: (files: File[]) => void;
}) {
  const [error, setError] = useState("");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Photos & video for the technician</CardTitle>
      </CardHeader>
      <CardBody className="space-y-3">
        <p className="text-xs text-ink-muted">
          Files are uploaded when you save the job. Photos up to 10 MB; videos
          up to 50 MB. MP4 is recommended.
        </p>
        <input
          type="file"
          multiple
          accept={MEDIA_ACCEPT}
          aria-label="Attach job photos or videos"
          onChange={(event) => {
            const added = Array.from(event.target.files ?? []);
            event.target.value = "";
            const invalid = added
              .map((file) => validateJobMedia(file))
              .find(Boolean);
            setError(invalid ?? "");
            if (!invalid) onChange([...files, ...added]);
          }}
        />
        {files.map((file, index) => (
          <div
            key={index}
            className="flex items-center justify-between gap-2 text-sm"
          >
            <span className="truncate">{file.name}</span>
            <button
              type="button"
              className="underline"
              onClick={() => onChange(files.filter((_, i) => i !== index))}
            >
              Remove
            </button>
          </div>
        ))}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </CardBody>
    </Card>
  );
}
export function TaskMedia({ taskId }: { taskId: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<string[]>([]);
  const media = useQuery({
    queryKey: ["task-media", taskId],
    queryFn: () => request<JobMedia[]>(`/tasks/${taskId}/media`),
    retry: false,
  });
  async function upload(files: File[]) {
    setBusy(true);
    setResults([]);
    try {
      for (const file of files) {
        try {
          await uploadJobMedia(taskId, file);
          setResults((old) => [...old, `${file.name}: uploaded`]);
        } catch (e) {
          setResults((old) => [
            ...old,
            `${file.name}: ${e instanceof Error ? e.message : "upload failed"}`,
          ]);
        }
      }
      await media.refetch();
    } finally {
      setBusy(false);
    }
  }
  if (
    media.error instanceof ApiError &&
    [404, 503].includes(media.error.status)
  )
    return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Photos & video</CardTitle>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          {busy ? "Uploading…" : "Attach files"}
        </Button>
        <input
          ref={input}
          className="hidden"
          type="file"
          multiple
          accept={MEDIA_ACCEPT}
          onChange={(event) => {
            const files = Array.from(event.target.files ?? []);
            event.target.value = "";
            void upload(files);
          }}
        />
      </CardHeader>
      <CardBody className="space-y-3">
        <p className="text-xs text-ink-muted">
          Visible to the assigned technician. JPG, PNG, WEBP · 10 MB; MP4, MOV,
          WEBM · 50 MB.
        </p>
        {media.isPending ? (
          <p>Loading files…</p>
        ) : media.isError ? (
          <p role="alert">
            Could not load files.{" "}
            <button type="button" onClick={() => void media.refetch()}>
              Retry
            </button>
          </p>
        ) : !media.data?.length ? (
          <p className="text-sm text-ink-muted">No files attached</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {media.data.map((file) => (
              <div
                key={file.id}
                className="min-w-0 rounded-md border border-line p-2"
              >
                {file.mime_type.startsWith("image/") ? (
                  <img
                    src={taskMediaUrl(taskId, file.id)}
                    alt={file.file_name}
                    className="h-44 w-full object-contain"
                    loading="lazy"
                  />
                ) : (
                  <video
                    src={taskMediaUrl(taskId, file.id)}
                    controls
                    preload="none"
                    className="h-44 w-full"
                  />
                )}
                <a
                  className="mt-2 block truncate text-sm underline"
                  href={taskMediaUrl(taskId, file.id)}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {file.file_name}
                </a>
                <p className="text-xs text-ink-muted">
                  {file.uploaded_by_name}
                </p>
              </div>
            ))}
          </div>
        )}
        {results.length > 0 && (
          <ul aria-live="polite" className="space-y-1 text-xs">
            {results.map((result, i) => (
              <li key={i}>{result}</li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}
