import React, { useState } from 'react';
import './FAQ.css';

const FAQ: React.FC = () => {
    const [isOpen, setIsOpen] = useState<boolean>(false);

    const toggleAnswer = () => {
        setIsOpen(prev => !prev);
    };

    return (
        <div className="faq">
            <h2 className="faq__question">배송은 얼마나 걸리나요?</h2>
            <button 
                className="faq__toggle-button" 
                onClick={toggleAnswer} 
                aria-expanded={isOpen} 
                aria-controls="faq-answer"
            >
                {isOpen ? '답변 닫기' : '답변 보기'}
            </button>
            {isOpen && (
                <p id="faq-answer" className="faq__answer">
                    배송은 2~3일 걸립니다.
                </p>
            )}
        </div>
    );
};

export default FAQ;
