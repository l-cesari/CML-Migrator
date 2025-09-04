# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please report it by:

1. **DO NOT** create a public GitHub issue
2. Email the security team at [cesariluca11@gmail.com]
3. Include a detailed description of the vulnerability
4. Provide steps to reproduce if possible
5. Include any relevant logs or screenshots

### What to expect:

- **Response Time**: We will acknowledge receipt within 48 hours
- **Investigation**: Initial assessment within 5 business days  
- **Updates**: Regular updates every 7 days during investigation
- **Resolution**: Security patches will be prioritized and released ASAP

## Security Best Practices

### For Users:
- Always use environment variables for credentials
- Never commit sensitive information to version control
- Use strong, unique passwords for CML access
- Enable SSL certificate verification in production
- Run migrations from secure, isolated networks
- Regularly update dependencies and monitor for vulnerabilities

### For Contributors:
- Follow secure coding practices
- Never hardcode credentials or sensitive data
- Use parameterized inputs to prevent injection attacks
- Implement proper error handling without information disclosure
- Add security tests for new features
- Review dependencies for known vulnerabilities

## Scope

This security policy covers:
- The main application code
- Configuration templates and examples
- CI/CD pipeline security
- Dependencies and third-party libraries

## Out of Scope

- Security of the underlying CML infrastructure
- Network security between client and CML server
- Operating system or environment security