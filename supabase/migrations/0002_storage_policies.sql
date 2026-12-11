-- Supabase Storage bucket and policies for uploaded files

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
  'contextdrop-files',
  'contextdrop-files',
  false,
  26214400, -- 25 MB default
  ARRAY[
    'application/pdf',
    'image/png',
    'image/jpeg',
    'text/csv',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'text/plain',
    'audio/mpeg',
    'audio/wav',
    'audio/x-wav'
  ]
)
ON CONFLICT (id) DO NOTHING;

-- Users can only read/write/delete inside their own <user_id>/... prefix
CREATE POLICY "Users can upload own files"
  ON storage.objects FOR INSERT
  WITH CHECK (
    bucket_id = 'contextdrop-files'
    AND auth.uid()::text = (storage.foldername(name))[1]
  );

CREATE POLICY "Users can view own files"
  ON storage.objects FOR SELECT
  USING (
    bucket_id = 'contextdrop-files'
    AND auth.uid()::text = (storage.foldername(name))[1]
  );

CREATE POLICY "Users can delete own files"
  ON storage.objects FOR DELETE
  USING (
    bucket_id = 'contextdrop-files'
    AND auth.uid()::text = (storage.foldername(name))[1]
  );
