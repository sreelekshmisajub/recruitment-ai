/* auth.js */

document.addEventListener('DOMContentLoaded', () => {
    // --- Shared Functions ---
    function showError(message) {
        alert(message);
    }

    function showSuccess(message) {
        alert(message);
    }

    function isSafeNextPath(path) {
        return typeof path === 'string' && path.startsWith('/') && !path.startsWith('//');
    }

    function normalizeMessage(value, fallback) {
        if (typeof value === 'string' && value.trim()) {
            return value.trim();
        }

        if (Array.isArray(value) && value.length) {
            const first = value[0];
            if (typeof first === 'string' && first.trim()) {
                return first.trim();
            }
        }

        return fallback;
    }

    function parseApiError(payload, fallback) {
        if (!payload || typeof payload !== 'object') {
            return { field: null, message: fallback };
        }

        if (payload.error) {
            return { field: null, message: normalizeMessage(payload.error, fallback) };
        }

        if (payload.detail) {
            return { field: null, message: normalizeMessage(payload.detail, fallback) };
        }

        const entries = Object.entries(payload);
        if (!entries.length) {
            return { field: null, message: fallback };
        }

        const [field, value] = entries[0];
        return {
            field,
            message: normalizeMessage(value, fallback),
        };
    }

    function setFieldValidity(input, message) {
        if (!input) {
            return;
        }

        input.setCustomValidity(message || '');
        if (message) {
            input.reportValidity();
        }
    }

    function clearFieldValidity(input) {
        setFieldValidity(input, '');
    }

    function isValidEmailAddress(value) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
    }

    function getPasswordValidationMessage(password) {
        if (!password || password.length < 8) {
            return 'Password must be at least 8 characters long.';
        }
        if (!/[A-Z]/.test(password)) {
            return 'Password must include at least one uppercase letter.';
        }
        if (!/[a-z]/.test(password)) {
            return 'Password must include at least one lowercase letter.';
        }
        if (!/\d/.test(password)) {
            return 'Password must include at least one number.';
        }
        if (!/[^A-Za-z0-9]/.test(password)) {
            return 'Password must include at least one special character.';
        }
        return '';
    }

    function validateLoginIdentifier(identifier) {
        if (!identifier) {
            return 'Enter your username or email address.';
        }

        if (identifier.includes('@') && !isValidEmailAddress(identifier)) {
            return 'Enter a valid email address.';
        }

        return '';
    }

    const queryParams = new URLSearchParams(window.location.search);
    const rawNext = queryParams.get('next');
    const safeNext = isSafeNextPath(rawNext) ? rawNext : null;

    function withNext(basePath) {
        if (!safeNext) {
            return basePath;
        }

        const separator = basePath.includes('?') ? '&' : '?';
        return `${basePath}${separator}next=${encodeURIComponent(safeNext)}`;
    }

    const registerLink = document.getElementById('register-link');
    if (registerLink) {
        registerLink.href = withNext('/register/');
    }

    const loginLink = document.getElementById('login-link');
    if (loginLink) {
        loginLink.href = withNext('/login/');
    }

    // --- Show/Hide Password Toggle ---
    const togglePasswordButtons = document.querySelectorAll('.toggle-password');
    togglePasswordButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const inputId = btn.getAttribute('data-target');
            const input = document.getElementById(inputId);
            const icon = btn.querySelector('i');

            if (!input) {
                return;
            }

            if (input.type === 'password') {
                input.type = 'text';
                icon.classList.remove('fa-eye');
                icon.classList.add('fa-eye-slash');
            } else {
                input.type = 'password';
                icon.classList.remove('fa-eye-slash');
                icon.classList.add('fa-eye');
            }
        });
    });

    // --- Registration Logic ---
    const registerForm = document.getElementById('register-form');
    if (registerForm) {
        const roleInputs = document.querySelectorAll('input[name="role"]');
        const recruiterFields = document.getElementById('recruiter-fields');

        const usernameInput = document.getElementById('username');
        const emailInput = document.getElementById('email');
        const passwordInput = document.getElementById('password');
        const confirmPasswordInput = document.getElementById('confirm_password');
        const companyNameInput = document.getElementById('company_name');

        const fieldIdMap = {
            username: 'username',
            email: 'email',
            password: 'password',
            company_name: 'company_name',
        };

        function toggleRecruiterFields(selectedRole) {
            const isRecruiter = selectedRole === 'recruiter';

            if (recruiterFields) {
                recruiterFields.style.display = isRecruiter ? 'block' : 'none';
                if (isRecruiter) {
                    recruiterFields.classList.add('animate-fade-in');
                }
            }

            if (companyNameInput) {
                companyNameInput.required = isRecruiter;
                if (!isRecruiter) {
                    setFieldValidity(companyNameInput, '');
                }
            }
        }

        roleInputs.forEach(input => {
            input.addEventListener('change', (e) => {
                toggleRecruiterFields(e.target.value);
            });
        });

        const initialRoleInput = document.querySelector('input[name="role"]:checked');
        toggleRecruiterFields(initialRoleInput ? initialRoleInput.value : 'candidate');

        [usernameInput, emailInput, passwordInput, confirmPasswordInput, companyNameInput].forEach(input => {
            if (!input) {
                return;
            }

            input.addEventListener('input', () => {
                clearFieldValidity(input);
                if (input === passwordInput && confirmPasswordInput) {
                    clearFieldValidity(confirmPasswordInput);
                }
            });
        });

        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();

            const username = usernameInput.value.trim();
            const email = emailInput.value.trim();
            const password = passwordInput.value;
            const confirmPassword = confirmPasswordInput.value;
            const roleInput = document.querySelector('input[name="role"]:checked');
            const role = roleInput ? roleInput.value : 'candidate';
            const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]').value;

            usernameInput.value = username;
            emailInput.value = email;
            clearFieldValidity(usernameInput);
            clearFieldValidity(emailInput);
            clearFieldValidity(passwordInput);
            clearFieldValidity(confirmPasswordInput);
            clearFieldValidity(companyNameInput);

            if (username.length < 3) {
                setFieldValidity(usernameInput, 'Username must be at least 3 characters long.');
            }

            if (!isValidEmailAddress(email)) {
                setFieldValidity(emailInput, 'Enter a valid email address.');
            }

            const passwordValidationMessage = getPasswordValidationMessage(password);
            if (passwordValidationMessage) {
                setFieldValidity(passwordInput, passwordValidationMessage);
            }

            if (password !== confirmPassword) {
                setFieldValidity(confirmPasswordInput, 'Passwords do not match.');
            }

            if (role === 'recruiter' && companyNameInput) {
                const companyName = companyNameInput.value.trim();
                if (!companyName) {
                    setFieldValidity(companyNameInput, 'Enter company name.');
                } else if (companyName.length < 2) {
                    setFieldValidity(companyNameInput, 'Company name must be at least 2 characters long.');
                }
            }

            if (!registerForm.checkValidity()) {
                registerForm.reportValidity();
                return;
            }

            const payload = { username, email, password, role };

            if (role === 'recruiter') {
                payload.company_name = companyNameInput.value.trim();
            }

            const submitBtn = registerForm.querySelector('button[type="submit"]');
            const originalBtnText = submitBtn.innerHTML;
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Creating Account...';

            try {
                const response = await fetch('/api/users/', {
                    method: 'POST',
                    headers: {
                        'Accept': 'application/json',
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify(payload),
                });

                const result = await response.json().catch(() => ({}));
                if (!response.ok) {
                    const parsedError = parseApiError(result, 'Registration failed.');
                    const fieldId = parsedError.field ? fieldIdMap[parsedError.field] : null;
                    const targetInput = fieldId ? document.getElementById(fieldId) : null;

                    if (targetInput) {
                        setFieldValidity(targetInput, parsedError.message);
                        submitBtn.disabled = false;
                        submitBtn.innerHTML = originalBtnText;
                        return;
                    }

                    throw new Error(parsedError.message);
                }

                showSuccess('Registration successful! Redirecting to login...');
                setTimeout(() => {
                    window.location.href = withNext('/login/');
                }, 2000);

            } catch (err) {
                showError(err.message);
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalBtnText;
            }
        });
    }

    // --- Login Logic ---
    const loginForm = document.getElementById('login-form');
    if (loginForm) {
        const identifierInput = document.getElementById('username');
        const passwordInput = document.getElementById('password');
        const roleSelector = document.getElementById('role-selector');
        const fieldIdMap = {
            username: 'username',
            password: 'password',
            role: 'role-selector',
        };

        [identifierInput, passwordInput, roleSelector].forEach(input => {
            if (!input) {
                return;
            }

            const eventName = input.tagName === 'SELECT' ? 'change' : 'input';
            input.addEventListener(eventName, () => {
                clearFieldValidity(input);
            });
        });

        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();

            const username = identifierInput.value.trim();
            const password = passwordInput.value;
            const role = roleSelector ? roleSelector.value : '';
            const csrfToken = document.querySelector('input[name="csrfmiddlewaretoken"]').value;
            const identifierValidationMessage = validateLoginIdentifier(username);
            const passwordValidationMessage = password.length < 8 ? 'Password must be at least 8 characters long.' : '';

            identifierInput.value = username;
            clearFieldValidity(identifierInput);
            clearFieldValidity(passwordInput);

            if (identifierValidationMessage) {
                setFieldValidity(identifierInput, identifierValidationMessage);
            }

            if (passwordValidationMessage) {
                setFieldValidity(passwordInput, passwordValidationMessage);
            }

            if (!loginForm.checkValidity()) {
                loginForm.reportValidity();
                return;
            }

            const submitBtn = loginForm.querySelector('button[type="submit"]');
            const originalBtnText = submitBtn.innerHTML;
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Authenticating...';

            try {
                const response = await fetch('/api/users/login/', {
                    method: 'POST',
                    headers: {
                        'Accept': 'application/json',
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({ username, password, role }),
                });

                const user = await response.json().catch(() => ({}));

                if (!response.ok) {
                    const parsedError = parseApiError(user, 'Invalid credentials. Please try again.');
                    const fieldId = parsedError.field ? fieldIdMap[parsedError.field] : null;
                    const targetInput = fieldId ? document.getElementById(fieldId) : null;

                    if (targetInput) {
                        setFieldValidity(targetInput, parsedError.message);
                        submitBtn.disabled = false;
                        submitBtn.innerHTML = originalBtnText;
                        return;
                    }

                    throw new Error(parsedError.message);
                }

                localStorage.setItem('user', JSON.stringify(user));

                if (safeNext) {
                    window.location.href = safeNext;
                    return;
                }

                // Redirection logic based on role
                if (user.role === 'recruiter') {
                    window.location.href = '/recruiter/dashboard/';
                } else if (user.role === 'candidate') {
                    window.location.href = '/candidate/dashboard/';
                } else if (user.is_staff || user.role === 'admin') {
                    window.location.href = '/admin-panel/';
                } else {
                    window.location.href = '/';
                }

            } catch (err) {
                showError(err.message);
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalBtnText;
            }
        });
    }
});
