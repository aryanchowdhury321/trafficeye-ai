import { useEffect, useState } from 'react';
import { API_BASE_URL, apiClient } from '../../api/client';

function normalizeApiPath(url: string): string {
  if (url.startsWith('/api/v1')) {
    return url.slice('/api/v1'.length);
  }
  if (url.startsWith(API_BASE_URL)) {
    return url.slice(API_BASE_URL.length);
  }
  return url;
}

export function useAuthorizedBlobUrl(url: string | null | undefined): {
  blobUrl: string | null;
  error: boolean;
} {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!url) {
      setBlobUrl(null);
      return;
    }
    let active = true;
    let objectUrl: string | null = null;
    setError(false);

    apiClient
      .get<Blob>(normalizeApiPath(url), { responseType: 'blob' })
      .then((res) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(res.data);
        setBlobUrl(objectUrl);
      })
      .catch(() => {
        if (active) setError(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  return { blobUrl, error };
}

export function AuthImage({
  src,
  alt,
  className = '',
  onClick,
}: {
  src: string;
  alt: string;
  className?: string;
  onClick?: () => void;
}) {
  const { blobUrl, error } = useAuthorizedBlobUrl(src);
  if (error) {
    return (
      <div
        className={`flex items-center justify-center bg-slate-800 text-slate-400 text-xs ${className}`}
      >
        Unavailable
      </div>
    );
  }
  if (!blobUrl) {
    return <div className={`bg-slate-800 animate-pulse ${className}`} />;
  }
  return <img src={blobUrl} alt={alt} className={className} onClick={onClick} />;
}

export function AuthVideo({
  src,
  className = '',
}: {
  src: string;
  className?: string;
}) {
  const { blobUrl, error } = useAuthorizedBlobUrl(src);
  if (error) {
    return (
      <div className={`p-6 text-center text-xs text-slate-400 bg-slate-900 ${className}`}>
        Video clip unavailable
      </div>
    );
  }
  if (!blobUrl) {
    return <div className={`h-64 bg-slate-800 animate-pulse rounded-lg ${className}`} />;
  }
  return <video src={blobUrl} controls className={className} />;
}
