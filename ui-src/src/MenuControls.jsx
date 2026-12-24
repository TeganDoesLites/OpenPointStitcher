import { Button, Checkbox, Divider, Group, Modal, NativeSelect, Text } from "@mantine/core";
import SettingSlider from "./SettingSlider.jsx";

// Small building blocks shared by every menu and tab body (the top bar's popover menus, Settings and Help modals).

// A menu command: icon, label, and its keyboard shortcut at the right. The page script binds most of these by id
// and may rewrite the label, so the label sits in its own [data-item-label] span. helpAnchor adds a "?" beside it
// (not inside: a button cannot hold another button).
export function Item({ id, title, icon: Icon, shortcut, helpAnchor, children, ...rest }) {
  const item = (
    <Button id={id} title={title} variant="subtle" color="gray" fullWidth size="xs" h={28} px={8} radius={0}
      justify="flex-start" c={rest.disabled ? "var(--dim)" : "var(--ink)"} fw={400}
      leftSection={Icon ? <Icon size={16} stroke={1.6} /> : <span style={{ width: 16 }} />}
      rightSection={shortcut && <Text component="span" data-shortcut fz={12} ff="var(--mono)" c="var(--dim)" ml={28}>
        {shortcut}</Text>}
      styles={{ label: { flex: 1, fontSize: 13 } }} {...rest}>
      <span data-item-label>{children}</span>
    </Button>
  );
  if (!helpAnchor) return item;
  return <Group gap={2} wrap="nowrap" pr={6} data-setting={helpAnchor}>{item}<HelpLink anchor={helpAnchor} onHelp={openHelpAt} /></Group>;
}

// Opens Help at one entry from anywhere (menus, panels). Help lives in MenuBar's root, so this goes by window events.
export function openHelpAt(anchor) {
  window.dispatchEvent(new Event("workspace:closemenus"));
  window.dispatchEvent(new CustomEvent("workspace:openHelp", { detail: { anchor } }));
}

export const MenuDivider = () => <Divider my={4} color="var(--line)" />;

// A label whose text the vanilla code rewrites (`$('opLab').textContent = ...`).
// It must have NO React-managed children or React's next render would fight that
// write; the starting text is set once from a ref instead.
export function LiveText({ id, initial }) {
  return (
    <Text
      component="span"
      id={id}
      size="xs"
      ff="var(--mono)"
      c="dimmed"
      ref={(el) => {
        if (el && !el.dataset.init) { el.textContent = initial; el.dataset.init = "1"; }
      }}
    />
  );
}

// A checkbox setting. mt adds space above it; shortcut shows at the right, as on a menu item; fz sets the label size.
export function Tg({ id, label, title, defaultChecked = false, indent = false, mt, helpAnchor, onHelp, shortcut, fz }) {
  return (
    <div data-setting={helpAnchor || id} title={title} style={{ marginLeft: indent ? 18 : 0, marginBottom: 6, marginTop: mt }}>
      <Group gap={4} wrap="nowrap" align="center">
        <Checkbox id={id} size="xs" label={label} defaultChecked={defaultChecked}
          styles={fz ? { label: { fontSize: fz } } : undefined} />
        {helpAnchor && <HelpLink anchor={helpAnchor} onHelp={onHelp} />}
        {shortcut && <Text component="span" data-shortcut fz={12} ff="var(--mono)" c="var(--dim)" ml="auto" pl={16}>
          {shortcut}</Text>}
      </Group>
    </div>
  );
}

export function SliderRow({ label, labId, labInitial, helpAnchor, onHelp, title, ...slider }) {
  return (
    <div data-setting={helpAnchor || slider.id}>
      <Group justify="space-between" mt={6} mb={2}>
        <Group gap={4}>
          <Text size="xs" ff="var(--mono)" c="dimmed" title={title}>{label}</Text>
          {helpAnchor && <HelpLink anchor={helpAnchor} onHelp={onHelp} />}
        </Group>
        <LiveText id={labId} initial={labInitial} />
      </Group>
      <SettingSlider title={title} {...slider} />
    </div>
  );
}

export function Heading({ children, first }) {
  return (
    <Text
      component="h2"
      size="xs"
      tt="uppercase"
      c="dimmed"
      px="sm"
      pt={first ? 8 : 10}
      pb={6}
      mt={first ? 0 : 6}
      style={{ letterSpacing: ".09em", ...(first ? {} : { borderTop: "1px solid var(--line)" }) }}
    >
      {children}
    </Text>
  );
}

// A drop-down setting, its "?" beside the label (a NativeSelect draws its own label). options: [value, label] pairs.
export function Choice({ id, label, options, onHelp, ...select }) {
  return (
    <NativeSelect id={id} size="xs" data={options.map(([value, text]) => ({ value, label: text }))} {...select}
      label={
        <Group gap={4} wrap="nowrap" data-setting={id}>
          <span>{label}</span>
          <HelpLink anchor={id} onHelp={onHelp} />
        </Group>
      } />
  );
}

// The Settings, Help and Run dialogs. They stay in the DOM when closed (keepMounted), because the page script binds to
// the ids inside once at load. marker becomes data-menu-modal, our own attribute: tests find the dialog's visibility
// through it, since keepMounted only toggles display on an ancestor. flush drops the body padding (tabbed dialogs).
export function MenuModal({ marker, flush = false, size = "lg", children, ...modal }) {
  return (
    <Modal keepMounted size={size} radius="xs" shadow="lg" withinPortal trapFocus={false} returnFocus={false}
      transitionProps={{ duration: 0 }} {...modal}
      styles={{ ...(flush ? { body: { padding: 0 } } : {}), content: { zoom: "var(--ui-zoom)" } }}>
      <div data-menu-modal={marker}>{children}</div>
    </Modal>
  );
}

export const Pad = ({ children }) => <div style={{ padding: "0 12px 10px" }}>{children}</div>;

// A "?" beside a control, opening its Help entry. Drawn only where onHelp is given.
export function HelpLink({ anchor, onHelp }) {
  if (!onHelp) return null;
  return (
    <button
      type="button"
      className="mc-help-link"
      title="More about this in Help"
      aria-label="More about this in Help"
      onClick={(e) => { e.preventDefault(); e.stopPropagation(); onHelp(anchor); }}
    >
      ?
    </button>
  );
}
