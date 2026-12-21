import { Icon, type IconName } from "./icons";

/** Shown in place of an empty list: a picture, a title and one line on what to do next. */
export default function Empty({ icon, title, hint }: { icon: IconName; title: string; hint: string }) {
  return (
    <div className="empty">
      <div className="art"><Icon name={icon} /></div>
      <h2>{title}</h2>
      <p>{hint}</p>
    </div>
  );
}
