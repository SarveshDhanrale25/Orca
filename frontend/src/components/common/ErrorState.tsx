type ErrorStateProps = {
  message?: string;
};

export default function ErrorState({ message = "Something went wrong." }: ErrorStateProps) {
  return <div className="rounded bg-red-50 p-3 text-sm text-red-700">{message}</div>;
}
