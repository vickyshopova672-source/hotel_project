const bg = {
  app: {
    name: "Хотелска система",
  },
  common: {
    save: "Запази",
    cancel: "Отказ",
    loading: "Зареждане…",
    language: "Език",
    back: "Назад",
  },
  languages: {
    bg: "Български",
    en: "English",
  },
  nav: {
    dashboard: "Табло",
  },
  user: {
    menu: "Потребителско меню",
    changePassword: "Смяна на парола",
    logout: "Изход",
    superadmin: "Суперадмин",
  },
  login: {
    title: "Вход в системата",
    email: "Имейл",
    password: "Парола",
    submit: "Вход",
  },
  password: {
    title: "Смяна на парола",
    forcedNotice: "Трябва да смените паролата си, преди да продължите.",
    current: "Текуща парола",
    new: "Нова парола",
    confirm: "Повторете новата парола",
    mismatch: "Паролите не съвпадат.",
    hint: "Поне 12 символа. Избягвайте лесни за отгатване думи и само цифри.",
    changed: "Паролата е сменена.",
  },
  recovery: {
    title: "Възстановяване на суперадмин",
    intro: "Въведете еднократния код, получен от администратора на базата данни, и нова парола.",
    code: "Код за възстановяване",
    submit: "Възстанови",
    success: "Паролата на суперадмина е сменена. Всички стари сесии са прекратени.",
    toLogin: "Към входа",
  },
  dashboard: {
    title: "Добре дошли, {{name}}",
    intro: "Модулите на системата ще се появяват тук в следващите стъпки.",
  },
  notFound: {
    title: "Страницата не е намерена",
    home: "Към началото",
  },
  validation: {
    required: "Полето е задължително.",
    email: "Невалиден имейл адрес.",
  },
  errors: {
    invalid_credentials: "Грешен имейл или парола, или акаунтът е временно заключен.",
    not_authenticated: "Сесията е изтекла. Влезте отново.",
    permission_denied: "Нямате права за това действие.",
    password_change_required: "Трябва да смените паролата си.",
    wrong_current_password: "Текущата парола не е вярна.",
    password_unchanged: "Новата парола трябва да е различна от текущата.",
    invalid_recovery_code: "Кодът е невалиден или е изтекъл.",
    superadmin_missing: "Няма суперадмин. Създайте го от сървъра.",
    throttled: "Твърде много опити. Опитайте отново по-късно.",
    validation_error: "Проверете въведените данни.",
    network_error: "Няма връзка със сървъра.",
    server_error: "Възникна грешка в сървъра.",
    unknown_error: "Възникна неочаквана грешка.",
  },
};

export default bg;
export type Messages = typeof bg;
