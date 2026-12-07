import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RegisterPage } from "./register-page";
import { LoginPage } from "./login-page";
import { SessionProvider } from "./session-provider";

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {status, headers: {"Content-Type":"application/json"}});
}
function Home() { const location = useLocation(); return <p data-testid="destination">{location.pathname}</p>; }
function install(options: { failOnce?: boolean; changedSchema?: boolean; invitation?: boolean; rejectInvite?: boolean; inventoryAgent?: boolean; registered?: boolean; mail?: boolean; loginConsent?: boolean } = {}) {
  let submissions = 0;
  let optionReads = 0;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith("/capabilities")) return json({status:"success",data:{self_registration_enabled:true,ticket_email_login_consent_required:options.loginConsent}});
    if (url.endsWith("/me")) return json({status:"error"},401);
    if (url.endsWith("/registration-options")) {
      optionReads++;
      const fields = options.changedSchema && optionReads>1 ? [
        {key:"full_name",label:"ФИО",type:"text",required:true},
        {key:"department_id",label:"Отдел",type:"select",required:true},
        {key:"phone",label:"Телефон или внутренний номер",type:"phone",required:true},
      ] : [];
      return json({status:"success",data:{departments:[{value:"real",label:"Юридический отдел"}],profile_schema:{fields,required_fields:[]},inventory_invitation_enabled:options.invitation,inventory_search_enabled:options.inventoryAgent !== undefined,registration_mail_enabled:options.mail,registration_ticket_mail_enabled:options.mail}});
    }
    if (url.endsWith("/registration-invitation") && options.invitation)
      return json({status:"success",data:{full_name:"Петров Иван Сергеевич",department:"Юридический отдел",department_id:"real"}});
    if (url.endsWith("/registration-inventory-search")) {
      const {query} = JSON.parse(String(init?.body));
      const employee = {full_name:"Петров Иван Сергеевич",department:"Юридический отдел",has_agent:options.inventoryAgent,registered:options.registered};
      if (query === "Сбой Поиска") return json({status:"error"},503);
      if (query === "Л") return json({status:"success",data:{people:[{...employee,full_name:"Ли Анна",has_agent:false}]}});
      const people = query === "Петров Ив"
        ? [employee, {...employee,full_name:"Петров Иван Петрович",registered:true}]
        : query === employee.full_name ? [employee] : [];
      return json({status:"success",data:{people,refine:query === "Петров Ив"}});
    }
    if (url.endsWith("/registration-mail-code")) return json({accepted:true},202);
    if (url.endsWith("/register-requester")) {
      submissions++;
      if (options.rejectInvite && JSON.parse(String(init?.body)).inventory_invite_code)
        return json({status:"error",error:"Приглашение недействительно",error_code:"REGISTRATION_CONFLICT"},409);
      if (options.failOnce && submissions === 1) throw new TypeError("Network failed");
      return json({status:"success",data:{user_login:"ipetrov2",actor_role:"user",profile_complete:true}},201);
    }
    if (url.endsWith("/login")) {
      if (options.loginConsent && JSON.parse(String(init?.body)).ticket_email_consent !== true)
        return json({status:"error",error:"Подтвердите служебные уведомления",error_code:"TICKET_EMAIL_CONSENT_REQUIRED"},400);
      return json({status:"success",data:{user_login:"ipetrov2",actor_role:"user",auth_type:"ui_token",default_workspace:"requester",available_workspaces:["requester"]}});
    }
    throw new Error("Unexpected route " + url);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
function show() {
  return render(<SessionProvider><MemoryRouter initialEntries={["/app/register?next=%2Fapp%2Frequester%2Fnew"]}>
    <Routes><Route path="/app/register" element={<RegisterPage/>}/><Route path="/app/login" element={<LoginPage/>}/><Route path="/app/requester" element={<Home/>}/></Routes>
  </MemoryRouter></SessionProvider>);
}
async function names() {
  fireEvent.change(await screen.findByLabelText("Фамилия"), {target:{value:"Петров"}});
  fireEvent.change(screen.getByLabelText("Имя", {exact:true}), {target:{value:"Иван"}});
  fireEvent.change(screen.getByLabelText("Отчество"), {target:{value:"Сергеевич"}});
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
}
async function contacts(position?:string) {
  fireEvent.focus(await screen.findByRole("combobox",{name:"Отдел"}));
  fireEvent.click(screen.getByRole("option",{name:"Юридический отдел"}));
  fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"), {target:{value:"1234"}});
  if(position) fireEvent.change(screen.getByLabelText("Должность"),{target:{value:position}});
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
}
async function password(fillMail = true) {
  fireEvent.change(await screen.findByLabelText("Пароль", {exact:true}), {target:{value:"Long-registration-password-43!"}});
  fireEvent.change(screen.getByLabelText("Повторите пароль"), {target:{value:"Long-registration-password-43!"}});
  if(fillMail && !screen.getByLabelText<HTMLInputElement>("Почта").value) {
    fireEvent.change(screen.getByLabelText("Почта"), {target:{value:"requester@example.test"}});
  }
  if(fillMail && !screen.getByLabelText<HTMLInputElement>("Код из письма").value) {
    fireEvent.change(screen.getByLabelText("Код из письма"), {target:{value:"01234567"}});
  }
  fireEvent.click(screen.getByRole("button", {name:"Зарегистрироваться"}));
}
afterEach(() => {vi.unstubAllGlobals(); sessionStorage.clear();});

describe("guided employee registration", () => {
  it("requires an email and its code before creating any account", async () => {
    const requests = install({mail:true});
    show(); await names(); await contacts();
    await password(false);
    expect(await screen.findByText("Укажите почту.", {selector:"span"})).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Почта"), {target:{value:"requester@example.test"}});
    fireEvent.click(screen.getByRole("button", {name:"Зарегистрироваться"}));
    expect(await screen.findByText("Код состоит из восьми цифр.")).toBeInTheDocument();
    expect(requests.mock.calls.some(([url]) => String(url).endsWith("/register-requester"))).toBe(false);
  });
  it("requests a code, verifies it with signup, and keeps it out of the retry draft", async () => {
    const requests = install({mail:true, failOnce:true});
    show(); await names(); await contacts();
    fireEvent.change(screen.getByLabelText("Почта"), {target:{value:"requester@example.test"}});
    fireEvent.click(screen.getByRole("button", {name:"Отправить код"}));
    expect(await screen.findByText(/Код действует 10 минут/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Запрос на отправку кода принят.");
    expect(screen.getByRole("status")).toHaveTextContent(/Если письмо не придёт, проверьте папку «Спам»/);
    expect(screen.getByRole("button", {name:"Запросить новый код"})).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Код из письма"), {target:{value:"01234567"}});
    fireEvent.click(screen.getByLabelText("Получать уведомления по заявкам на почту"));
    await password();
    await screen.findByRole("button", {name:"Повторить завершение"});
    expect(sessionStorage.getItem("helpdesk.requester-registration.v1")).not.toContain("01234567");
    const issue = requests.mock.calls.find(([url]) => String(url).endsWith("/registration-mail-code"));
    const submit = requests.mock.calls.find(([url]) => String(url).endsWith("/register-requester"));
    expect(JSON.parse(String(submit?.[1]?.body))).toMatchObject({
      ...JSON.parse(String(issue?.[1]?.body)), email_code:"01234567", email_notifications:true,
    });
  });
  it("takes a newly registered requester to the real login consent form", async () => {
    const requests = install({mail:true, loginConsent:true});
    show(); await names(); await contacts(); await password();
    expect(await screen.findByLabelText("Логин")).toHaveValue("ipetrov2");
    expect(screen.getByText(/Аккаунт создан/)).toBeInTheDocument();
    const consent = await screen.findByRole("checkbox", {name:"Принимаю служебные уведомления по своим заявкам"});
    expect(consent).not.toBeChecked();
    expect(screen.getByLabelText("Пароль", {exact:true})).toHaveValue("");
    expect(sessionStorage.getItem("helpdesk.requester-registration.v1")).toBeNull();
    expect(requests.mock.calls.filter(([url]) => String(url).endsWith("/register-requester"))).toHaveLength(1);
    expect(requests.mock.calls.filter(([url]) => String(url).endsWith("/login")).every(
      ([, init]) => JSON.parse(String(init?.body)).ticket_email_consent !== true,
    )).toBe(true);
  });
  it("fills an inventory match without an agent and submits ordinary registration", async () => {
    const requests = install({inventoryAgent:false, invitation:true});
    show();
    const search = await screen.findByLabelText("Поиск сотрудника");
    expect(screen.queryByLabelText("Фамилия")).not.toBeInTheDocument();
    expect(screen.getByRole("button", {name:"Продолжить"})).toBeDisabled();
    fireEvent.change(search, {target:{value:"Петров Ив"}});
    expect(await screen.findByText(/Показаны первые совпадения/)).toBeInTheDocument();
    const registered = screen.getByRole("button", {name:/Петров Иван Петрович.*Аккаунт уже создан/});
    expect(registered).toBeDisabled();
    fireEvent.click(registered);
    expect(screen.getByRole("button", {name:"Продолжить"})).toBeDisabled();
    expect(search).toHaveValue("Петров Ив");
    fireEvent.click(await screen.findByRole("button", {name:/Петров Иван Сергеевич.*Юридический отдел/}));
    expect(screen.getByText(/Привязанный агент не найден/)).toBeInTheDocument();
    expect(search).toHaveValue("Петров Иван Сергеевич");
    expect(screen.queryByLabelText("Фамилия")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
    expect(screen.getByRole("combobox", {name:"Отдел"})).toHaveValue("Юридический отдел");
    fireEvent.click(screen.getByRole("button", {name:"Назад"}));
    expect(screen.getByLabelText("Поиск сотрудника")).toHaveValue("Петров Иван Сергеевич");
    fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
    fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"), {target:{value:"1234"}});
    fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
    await password();
    expect(await screen.findByTestId("destination")).toHaveTextContent("/app/requester");
    const submission = requests.mock.calls.find(([url]) => String(url).endsWith("/register-requester"));
    expect(JSON.parse(String(submission?.[1]?.body))).toMatchObject({last_name:"Петров",department_id:"real",inventory_employee_selected:true});
    expect(JSON.parse(String(submission?.[1]?.body))).not.toHaveProperty("inventory_invite_code");
  });
  it("keeps a single registered employee visible without allowing selection", async () => {
    install({inventoryAgent:true, registered:true});
    show();
    const search = await screen.findByLabelText("Поиск сотрудника");
    fireEvent.change(search, {target:{value:"Петров Иван Сергеевич"}});
    const result = await screen.findByRole("button", {name:/Петров Иван Сергеевич.*Аккаунт уже создан/});
    expect(result).toBeDisabled();
    fireEvent.click(result);
    expect(screen.getByRole("button", {name:"Продолжить"})).toBeDisabled();
    expect(screen.queryByText(/Найден привязанный агент/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Фамилия")).not.toBeInTheDocument();
  });
  it.each([
    ["Новый Сотрудник", "Сотрудник не найден."],
    ["Сбой Поиска", "Поиск недоступен."],
  ])("opens manual name entry after searching for %s", async (query, message) => {
    const requests = install({inventoryAgent:true});
    show();
    fireEvent.change(await screen.findByLabelText("Поиск сотрудника"), {target:{value:query}});
    expect(screen.getByText("Ищем сотрудника…")).toBeInTheDocument();
    expect(screen.queryByLabelText("Фамилия")).not.toBeInTheDocument();
    expect(await screen.findByText(message,{exact:false})).toBeInTheDocument();
    expect(screen.getByLabelText("Фамилия")).toHaveValue("");
    await names();
    await contacts();
    await password();
    expect(await screen.findByTestId("destination")).toHaveTextContent("/app/requester");
    const submission = requests.mock.calls.find(([url]) => String(url).endsWith("/register-requester"));
    expect(JSON.parse(String(submission?.[1]?.body))).toMatchObject({last_name:"Петров",first_name:"Иван"});
    expect(JSON.parse(String(submission?.[1]?.body))).not.toHaveProperty("inventory_invite_code");
  });
  it("starts on the first letter and fills a result without a patronymic", async () => {
    const requests = install({inventoryAgent:false});
    show();
    fireEvent.change(await screen.findByLabelText("Поиск сотрудника"), {target:{value:"Л"}});
    fireEvent.click(await screen.findByRole("button", {name:/Ли Анна.*Юридический отдел/}));
    fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
    expect(screen.getByRole("combobox", {name:"Отдел"})).toHaveValue("Юридический отдел");
    fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"), {target:{value:"1234"}});
    fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
    await password();
    expect(await screen.findByTestId("destination")).toBeInTheDocument();
    const submission = requests.mock.calls.find(([url]) => String(url).endsWith("/register-requester"));
    expect(JSON.parse(String(submission?.[1]?.body))).toMatchObject({
      last_name:"Ли", first_name:"Анна", patronymic:"", department_id:"real",
    });
  });
  it("uses one department input for search and explicit keyboard selection", async () => {
    install(); show(); await names();
    const department = screen.getByRole("combobox", { name: "Отдел" });
    expect(department.tagName).toBe("INPUT");
    expect(screen.queryByLabelText("Найти отдел")).not.toBeInTheDocument();
    fireEvent.focus(department);
    fireEvent.change(department, {target:{value:"юрид"}});
    fireEvent.keyDown(department, {key:"ArrowDown"});
    fireEvent.keyDown(department, {key:"Enter"});
    expect(department).toHaveValue("Юридический отдел");
    expect(screen.getByLabelText("Телефон или внутренний номер")).toBeInTheDocument();
    fireEvent.focus(department);
    fireEvent.change(department, {target:{value:"такого отдела нет"}});
    fireEvent.blur(department);
    fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"),{target:{value:"1234"}});
    fireEvent.click(screen.getByRole("button",{name:"Продолжить"}));
    expect(screen.getByRole("alert")).toHaveTextContent("Заполните обязательные поля профиля");
  });
  it("shows and hides both password values without submitting or losing them", async () => {
    const requests=install(); show(); await names(); await contacts();
    const first=screen.getByLabelText("Пароль",{exact:true});
    const second=screen.getByLabelText("Повторите пароль");
    fireEvent.change(first,{target:{value:"Synthetic-long-password-43!"}});
    fireEvent.change(second,{target:{value:"Synthetic-long-password-43!"}});
    fireEvent.click(screen.getByRole("button",{name:"Показать пароль"}));
    expect(first).toHaveAttribute("type","text");
    expect(second).toHaveAttribute("type","password");
    fireEvent.click(screen.getByRole("button",{name:"Показать повтор пароля"}));
    expect(second).toHaveAttribute("type","text");
    fireEvent.click(screen.getByRole("button",{name:"Скрыть пароль"}));
    expect(first).toHaveAttribute("type","password");
    expect(first).toHaveValue("Synthetic-long-password-43!");
    expect(requests.mock.calls.some(([url])=>String(url).endsWith('/register-requester'))).toBe(false);
  });
  it("retains name/profile values going backwards and previews the generated login", async () => {
    install(); show(); await names();
    expect(screen.getByText("ipetrov")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", {name:"Назад"}));
    expect(screen.getByLabelText("Фамилия")).toHaveValue("Петров");
    expect(screen.getByLabelText("Имя", {exact:true})).toHaveValue("Иван");
    expect(screen.queryByLabelText("Локация")).not.toBeInTheDocument();
  });
  it("finishes the complete profile, uses actual login, opens home and never creates a ticket", async () => {
    const requests = install(); show(); await names(); await contacts(); await password();
    expect(await screen.findByTestId("destination")).toHaveTextContent("/app/requester");
    const calls = requests.mock.calls;
    const signup = calls.find(([input]) => String(input).endsWith("/register-requester"));
    expect(JSON.parse(String(signup?.[1]?.body))).toMatchObject({first_name:"Иван",last_name:"Петров",department_id:"real",phone:"1234"});
    const login = calls.find(([input]) => String(input).endsWith("/login"));
    expect(JSON.parse(String(login?.[1]?.body)).login).toBe("ipetrov2");
    expect(calls.some(([input]) => String(input).includes("/tickets"))).toBe(false);
    expect(JSON.stringify({...sessionStorage})).not.toContain("Long-registration-password");
  });
  it("reuses the same attempt after an uncertain response", async () => {
    const requests = install({failOnce:true}); show(); await names(); await contacts(); await password();
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", {name:"Повторить завершение"}));
    await screen.findByTestId("destination");
    const calls = requests.mock.calls.filter(([input]) => String(input).endsWith("/register-requester"));
    expect(calls).toHaveLength(2);
    expect(JSON.parse(String(calls[0][1]?.body)).request_id).toBe(JSON.parse(String(calls[1][1]?.body)).request_id);
  });
  it("resumes an uncertain attempt after remount without persisting passwords", async () => {
    const requests = install({failOnce:true,changedSchema:true});
    const first = show(); await names(); await contacts("Инженер"); await password();
    await screen.findByRole("alert"); first.unmount();
    expect(JSON.stringify({...sessionStorage})).not.toContain("Long-registration-password");
    show();
    expect(await screen.findByLabelText("Пароль", {exact:true})).toHaveValue("");
    expect(screen.getByText("Петров Иван Сергеевич")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Пароль", {exact:true}), {target:{value:"Long-registration-password-43!"}});
    fireEvent.change(screen.getByLabelText("Повторите пароль"), {target:{value:"Long-registration-password-43!"}});
    fireEvent.click(screen.getByRole("button", {name:"Повторить завершение"}));
    await screen.findByTestId("destination");
    const calls = requests.mock.calls.filter(([input]) => String(input).endsWith("/register-requester"));
    expect(calls).toHaveLength(2);
    expect(JSON.parse(String(calls[1][1]?.body)).position).toBe("Инженер");
    const {email_code, ...original} = JSON.parse(String(calls[0][1]?.body));
    expect(email_code).toBe("01234567");
    expect(JSON.parse(String(calls[1][1]?.body))).toEqual(original);
  });
});



it("uses the selected invitation and asks for the code again after an uncertain reload", async () => {
  const code = "fixture-invitation-code-".padEnd(43, "x");
  const requests = install({ failOnce: true, invitation: true });
  const initial = show();
  fireEvent.click(await screen.findByText("У меня есть приглашение"));
  fireEvent.change(await screen.findByLabelText("Код приглашения"), {target:{value:code}});
  fireEvent.click(screen.getByRole("button", {name:"Проверить код"}));
  fireEvent.click(await screen.findByRole("button", {name:"Это моя запись"}));
  expect(screen.getByLabelText("Фамилия")).toHaveValue("Петров");
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
  expect(screen.queryByRole("combobox", {name:"Отдел"})).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"), {target:{value:"1234"}});
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
  await password();
  await screen.findByRole("alert");
  expect(JSON.stringify({...sessionStorage})).not.toContain(code);
  initial.unmount();
  show();
  expect(await screen.findByLabelText("Код приглашения")).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Пароль", {exact:true}), {target:{value:"Long-registration-password-43!"}});
  fireEvent.change(screen.getByLabelText("Повторите пароль"), {target:{value:"Long-registration-password-43!"}});
  fireEvent.click(screen.getByRole("button", {name:"Повторить завершение"}));
  expect(screen.getByRole("alert")).toHaveTextContent("Введите код приглашения");
  fireEvent.change(screen.getByLabelText("Код приглашения"), {target:{value:code}});
  fireEvent.click(screen.getByRole("button", {name:"Повторить завершение"}));
  await screen.findByTestId("destination");
  const attempts = requests.mock.calls.filter(([url])=>String(url).endsWith("/register-requester"));
  expect(attempts).toHaveLength(2);
  const {email_code, ...original} = JSON.parse(String(attempts[0][1]?.body));
  expect(email_code).toBe("01234567");
  expect(JSON.parse(String(attempts[1][1]?.body))).toEqual(original);
  expect(JSON.parse(String(attempts[1][1]?.body))).toMatchObject({inventory_invite_code:code, department_id:"real"});
});



it("can explicitly start normal registration after a rejected invitation", async () => {
  const requests = install({ invitation: true, rejectInvite: true });
  show();
  fireEvent.click(await screen.findByText("У меня есть приглашение"));
  fireEvent.change(await screen.findByLabelText("Код приглашения"), {target:{value:"a".repeat(43)}});
  fireEvent.click(screen.getByRole("button", {name:"Проверить код"}));
  fireEvent.click(await screen.findByRole("button", {name:"Это моя запись"}));
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
  fireEvent.change(screen.getByLabelText("Телефон или внутренний номер"), {target:{value:"1234"}});
  fireEvent.click(screen.getByRole("button", {name:"Продолжить"}));
  await password();
  fireEvent.click(await screen.findByRole("button", {name:"Продолжить без приглашения"}));
  await names();
  await contacts();
  await password();
  await screen.findByTestId("destination");
  const attempts = requests.mock.calls.filter(([url])=>String(url).endsWith("/register-requester"));
  expect(attempts).toHaveLength(2);
  const [invited, standard] = attempts.map(([,init]) => JSON.parse(String(init?.body)));
  expect(standard.request_id).not.toBe(invited.request_id);
  expect(standard).not.toHaveProperty("inventory_invite_code");
});
